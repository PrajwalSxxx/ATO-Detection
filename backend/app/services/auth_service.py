"""Auth service: orchestrates the full login decision pipeline."""
from __future__ import annotations
import uuid
import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import (
    InvalidCredentialsError,
    AccountLockedError,
    AccountDisabledError,
)
from app.core.security import timing_safe_verify, start_session, hash_password
from app.models.user import User
from app.models.account_security import PendingSessionMFA
from app.models.login_event import LoginEvent
from app.models.risk import RiskAssessment
from fastapi import HTTPException
from app.services.campaign_service import active_sources, notify_campaigns, password_delay, record_failure
from app.services.telemetry_service import parse_telemetry
from app.services.geo_service import get_geo
from app.services.device_service import get_or_create_device
from app.services.feature_service import compute_features
from app.services.risk_service import compute_risk_score, MLResult
from app.services.alert_service import create_alert_for_risk
from app.services.decision_explanation import explain_decision
from app.services.audit_service import write_audit_log
from app.utils.phone_utils import mask_phone_number
from app.core.websocket_manager import ws_manager
from app.ml.model_registry import model_registry
from app.ml.inference import predict
from app.ml.feature_pipeline import feature_vector_to_array


def get_user_by_email(db: Session, email: str) -> Optional[User]:
    return db.query(User).filter(User.email == email).first()


def process_login(
    db: Session,
    email: str,
    password: str,
    ip_address: str,
    user_agent: Optional[str],
    device_fingerprint: Optional[str] = None,
    device_category: Optional[str] = None,
    ip_source: str = "direct",
    ip_trust_status: str = "verified",
    is_simulation: bool = False,
    campaign_ip: Optional[str] = None,
) -> dict:
    """
    Full login decision pipeline:
    1. Credential validation (timing-safe)
    2. Account status checks
    3. Telemetry & geo
    4. Device analysis
    5. Feature extraction
    6. ML inference
    7. Risk scoring
    8. Decision: allow / mfa / block
    9. Persist login event + risk assessment
    10. Create alert if needed
    11. Return result
    """
    now = datetime.now(timezone.utc)
    user = get_user_by_email(db, email)

    telemetry = parse_telemetry(user_agent, device_fingerprint, device_category)
    campaign_ip = campaign_ip or ip_address
    clock = now.replace(tzinfo=None)
    def failure(reason):
        return record_failure(db, email, campaign_ip, telemetry.fingerprint_hash, reason,
                              device_present=bool(device_fingerprint), simulated=is_simulation, now=clock)

    def reject(reason, error):
        ids = failure(reason)
        db.commit()
        notify_campaigns(ids)
        raise error

    delay = 0 if is_simulation else password_delay(db, email, clock)
    if delay:
        reject("cooldown", HTTPException(status_code=429, detail=f"Try signing in again in {delay} seconds."))

    # Timing-safe credential check
    stored_hash = user.hashed_password if user else None
    password_ok = timing_safe_verify(password, stored_hash)

    if not user or not password_ok:
        ids = failure("invalid_password")
        if user:
            user.failed_login_count = (user.failed_login_count or 0) + 1
            db.add(user)
            evt = _create_login_event(
                user.id, ip_address, user_agent, success=False,
                failure_reason="INVALID_PASSWORD", now=now, fingerprint_hash=telemetry.fingerprint_hash,
                ip_source=ip_source, ip_trust_status=ip_trust_status,
                browser=telemetry.browser_name, browser_version=telemetry.browser_version,
                os=telemetry.os_name, os_version=telemetry.os_version,
                device_category=telemetry.device_category,
                is_simulated=is_simulation,
            )
            db.add(evt)
            write_audit_log(db, "LOGIN_FAILED", user_id=user.id, ip_address=ip_address,
                            user_agent=user_agent, status="failure",
                            details={"reason": "invalid_password"})
        db.commit()
        notify_campaigns(ids)
        raise InvalidCredentialsError()

    # Account status
    if settings.APP_ENV == "production" and not user.phone_verified:
        reject("unverified", AccountDisabledError("Verify your registered mobile number before signing in."))
    if not user.is_active:
        reject("disabled", AccountDisabledError())
    if user.is_locked:
        reject("locked", AccountLockedError("Account blocked. Contact an administrator."))

    # Reset failed count on successful credential validation
    user.failed_login_count = 0
    db.add(user)

    # Telemetry & geo
    geo = get_geo(ip_address, is_simulation=is_simulation)

    # Device analysis
    device_analysis = get_or_create_device(db, user.id, telemetry, ip_address)
    db.flush()

    # Feature extraction
    features = compute_features(db, user.id, ip_address, geo, device_analysis, login_time=now)

    # ML inference
    if model_registry.model_loaded:
        feature_arr = feature_vector_to_array(features)
        ml_raw = predict(feature_arr, model_registry)
        ml_result = MLResult(
            anomaly_score=ml_raw["anomaly_score"],
            raw_score=ml_raw["raw_score"],
            is_anomaly=ml_raw["is_anomaly"],
            model_loaded=True,
        )
    else:
        ml_result = MLResult(anomaly_score=0.0, raw_score=0.0, is_anomaly=False, model_loaded=False)

    # Risk scoring
    risk_result = compute_risk_score(features, ml_result)

    # Security policy: Never use unverified client-reported IP for automated blocking decisions!
    # If high risk was derived from unverified client-reported IP, downgrade BLOCK to REQUIRE_MFA
    final_decision = risk_result.decision
    if db.get(PendingSessionMFA, user.id) and final_decision == "allow":
        final_decision = "mfa"
    if ip_trust_status == "unverified" and final_decision == "block":
        final_decision = "mfa"

    if final_decision == "allow" and active_sources(
        db, campaign_ip, telemetry.fingerprint_hash if device_fingerprint else None, clock, is_simulation
    ).first():
        final_decision = "mfa"
    campaign_updates = failure("risk_block") if final_decision == "block" else set()

    if final_decision == "block" and features.country_changed and not is_simulation and geo.get("provider") != "mock":
        user.is_locked = True
        user.active_session_id = "revoked"

    # Create login event
    evt = _create_login_event(
        user.id, ip_address, user_agent,
        success=(final_decision == "allow"),
        failure_reason={"mfa": "MFA_PENDING", "block": "RISK_BLOCK"}.get(final_decision), now=now,
        fingerprint_hash=telemetry.fingerprint_hash,
        browser=telemetry.browser_name,
        browser_version=telemetry.browser_version,
        os=telemetry.os_name,
        os_version=telemetry.os_version,
        ip_source=ip_source,
        ip_trust_status=ip_trust_status,
        country=geo.get("country"), region=geo.get("region"), city=geo.get("city"),
        latitude=geo.get("latitude"), longitude=geo.get("longitude"),
        geo_provider=geo.get("provider"),
        geo_status=geo.get("geo_status"),
        is_new_device=features.is_new_device == 1,
        is_new_ip=features.is_new_ip == 1,
        mfa_required=(final_decision == "mfa"),
        device_category=telemetry.device_category,
        is_vpn=bool(geo.get("is_vpn", False)),
        vpn_status=geo.get("vpn_status", "not_detected"),
        is_proxy=bool(geo.get("is_proxy", False)),
        proxy_status=geo.get("proxy_status", "not_detected"),
        is_tor=bool(geo.get("is_tor", False)),
        tor_status=geo.get("tor_status", "not_detected"),
        is_datacenter=bool(geo.get("is_datacenter", False)),
        datacenter_status=geo.get("datacenter_status", "not_detected"),
        isp=geo.get("isp"),
        asn=geo.get("asn"),
        prev_country=getattr(features, "prev_country", None),
        prev_city=getattr(features, "prev_city", None),
        geo_distance_km=features.geo_distance_km,
        impossible_travel=bool(features.impossible_travel_flag),
        is_simulated=is_simulation,
    )
    db.add(evt)
    db.flush()

    # Persist risk assessment
    risk_rec = RiskAssessment(
        id=str(uuid.uuid4()),
        user_id=user.id,
        login_event_id=evt.id,
        risk_score=risk_result.score,
        risk_level=risk_result.level,
        ml_anomaly_score=ml_result.anomaly_score,
        decision=final_decision,
        confidence=risk_result.confidence,
        reasons=json.dumps([
            {"factor": r.factor, "points": r.points, "description": r.description}
            for r in risk_result.reasons
        ]),
        features_snapshot=json.dumps({
            "failed_attempts_15min": features.failed_attempts_15min,
            "failed_attempts_1h": features.failed_attempts_1h,
            "is_new_device": features.is_new_device,
            "is_new_ip": features.is_new_ip,
            "geo_distance_km": features.geo_distance_km,
            "country_changed": features.country_changed,
            "impossible_travel": bool(features.impossible_travel_flag),
            "is_vpn": geo.get("is_vpn", False),
            "is_tor": geo.get("is_tor", False),
        }),
    )
    db.add(risk_rec)

    # Create alert if needed
    network_alert = bool(evt.is_vpn or evt.is_proxy or evt.is_tor)
    context = f"Account {user.email}. Exit IP country: {evt.country or 'Unknown'}. IP source: {ip_source}."
    if is_simulation or geo.get("provider") == "mock":
        context = "Simulated network data. " + context
    create_alert_for_risk(db, user.id, evt.id, risk_result, network_alert=network_alert, context=context)

    if final_decision == "allow":
        user.last_login_at = now
    token = start_session(user, evt.id) if final_decision == "allow" and not is_simulation else None
    audit_event, audit_status = {
        "allow": ("LOGIN_SUCCESS", "success"),
        "mfa": ("LOGIN_CHALLENGED", "pending"),
        "block": ("LOGIN_BLOCKED", "failure"),
    }[final_decision]
    write_audit_log(
        db, audit_event, user_id=user.id, ip_address=ip_address,
        user_agent=user_agent, status=audit_status,
        details={"risk_level": risk_result.level, "decision": final_decision},
    )

    db.commit()

    notify_campaigns(campaign_updates)

    # Real-time WebSocket Broadcast to Admin Dashboard
    try:
        ws_event = {
            "type": "login_event",
            "event_id": evt.id,
            "user_id": user.id,
            "email": user.email,
            "role": user.role,
            "timestamp": now.isoformat().replace("+00:00", "Z"),
            "ip_address": ip_address,
            "ip_source": ip_source,
            "ip_trust_status": ip_trust_status,
            "device": {
                "fingerprint": telemetry.fingerprint_hash,
                "browser": telemetry.browser_name,
                "browser_version": telemetry.browser_version,
                "os": telemetry.os_name,
                "os_version": telemetry.os_version,
                "category": telemetry.device_category,
                "is_new": bool(features.is_new_device == 1),
            },
            "location": {
                "country": geo.get("country"),
                "region": geo.get("region"),
                "city": geo.get("city"),
                "geo_provider": geo.get("provider"),
                "geo_status": geo.get("geo_status"),
                "prev_country": getattr(features, "prev_country", None),
                "prev_city": getattr(features, "prev_city", None),
                "distance_km": features.geo_distance_km,
                "speed_kmh": getattr(features, "calculated_speed_kmh", 0.0),
                "impossible_travel": bool(features.impossible_travel_flag),
            },
            "threats": {
                "is_vpn": bool(geo.get("is_vpn", False)),
                "vpn_status": geo.get("vpn_status", "not_detected"),
                "is_proxy": bool(geo.get("is_proxy", False)),
                "proxy_status": geo.get("proxy_status", "not_detected"),
                "is_tor": bool(geo.get("is_tor", False)),
                "tor_status": geo.get("tor_status", "not_detected"),
                "is_datacenter": bool(geo.get("is_datacenter", False)),
                "datacenter_status": geo.get("datacenter_status", "not_detected"),
                "isp": geo.get("isp"),
                "asn": geo.get("asn"),
                "provider": geo.get("provider"),
            },
            "risk": {
                "score": risk_result.score,
                "level": risk_result.level,
                "decision": final_decision,
                "reasons": [{"factor": r.factor, "points": r.points, "description": r.description} for r in risk_result.reasons],
                "explanation": explain_decision(
                    final_decision,
                    [{"factor": r.factor, "points": r.points, "description": r.description} for r in risk_result.reasons],
                    evt.failure_reason,
                ),
                "ml_anomaly_score": ml_result.anomaly_score,
            },
            "mfa": {
                "required": bool(final_decision == "mfa"),
                "phone_masked": mask_phone_number(user.phone_number) if user and user.phone_number else None,
                "delivery_status": "pending" if final_decision == "mfa" else None,
            },
            "is_simulated": is_simulation,
        }
        ws_manager.broadcast_security_event(ws_event)
    except Exception as ws_err:
        pass

    # Build response
    result = {
        "decision": final_decision,
        "risk_score": risk_result.score,
        "risk_level": risk_result.level,
        "login_event_id": evt.id,
        "user_id": user.id,
        "email": user.email,
        "role": user.role,
        "ip_address": ip_address,
        "ip_source": ip_source,
        "ip_trust_status": ip_trust_status,
        "browser": telemetry.browser_name,
        "os": telemetry.os_name,
        "country": geo.get("country"),
        "city": geo.get("city"),
    }

    if token:
        result["access_token"] = token
        result["token_type"] = "bearer"
    elif final_decision == "mfa":
        result["mfa_required"] = True
        result["message"] = "MFA verification required"
    elif final_decision == "block":
        result["blocked"] = True
        result["message"] = "Login blocked due to high risk"

    return result


def _create_login_event(
    user_id: str, ip_address: str, user_agent: Optional[str],
    success: bool, failure_reason: Optional[str], now: datetime,
    fingerprint_hash: Optional[str] = None,
    browser: Optional[str] = None,
    browser_version: Optional[str] = None,
    os: Optional[str] = None,
    os_version: Optional[str] = None,
    ip_source: str = "direct",
    ip_trust_status: str = "verified",
    country: Optional[str] = None, region: Optional[str] = None, city: Optional[str] = None,
    latitude: Optional[float] = None, longitude: Optional[float] = None,
    geo_provider: Optional[str] = None,
    geo_status: Optional[str] = None,
    is_new_device: bool = False, is_new_ip: bool = False, mfa_required: bool = False,
    device_category: Optional[str] = None,
    is_vpn: bool = False,
    vpn_status: str = "not_detected",
    is_proxy: bool = False,
    proxy_status: str = "not_detected",
    is_tor: bool = False,
    tor_status: str = "not_detected",
    is_datacenter: bool = False,
    datacenter_status: str = "not_detected",
    isp: Optional[str] = None,
    asn: Optional[str] = None,
    prev_country: Optional[str] = None,
    prev_city: Optional[str] = None,
    geo_distance_km: Optional[float] = None,
    impossible_travel: bool = False,
    is_simulated: bool = False,
) -> LoginEvent:
    return LoginEvent(
        id=str(uuid.uuid4()),
        user_id=user_id,
        ip_address=ip_address,
        ip_source=ip_source,
        ip_trust_status=ip_trust_status,
        user_agent=user_agent,
        fingerprint_hash=fingerprint_hash,
        browser=browser,
        browser_version=browser_version,
        os=os,
        os_version=os_version,
        country=country,
        region=region,
        city=city,
        latitude=latitude,
        longitude=longitude,
        geo_provider=geo_provider,
        geo_status=geo_status,
        success=success,
        failure_reason=failure_reason,
        is_new_device=is_new_device,
        is_new_ip=is_new_ip,
        mfa_required=mfa_required,
        mfa_completed=False,
        created_at=now,
        device_category=device_category,
        is_vpn=is_vpn,
        vpn_status=vpn_status,
        is_proxy=is_proxy,
        proxy_status=proxy_status,
        is_tor=is_tor,
        tor_status=tor_status,
        is_datacenter=is_datacenter,
        datacenter_status=datacenter_status,
        isp=isp,
        asn=asn,
        prev_country=prev_country,
        prev_city=prev_city,
        geo_distance_km=geo_distance_km,
        impossible_travel=impossible_travel,
        is_simulated=is_simulated,
    )
