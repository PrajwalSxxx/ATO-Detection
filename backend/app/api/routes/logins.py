"""Login events and simulation API routes."""
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.dependencies import get_db_session, admin_required, analyst_or_admin_required, any_authenticated
from app.core.exceptions import ResourceNotFoundError
from app.models.login_event import LoginEvent
from app.models.risk import RiskAssessment
from app.models.user import User
from app.schemas.login import (
    LoginEventSchema,
    LoginEventListResponse,
    SimulateLoginRequest,
)
from app.services.auth_service import process_login
from app.services.decision_explanation import explain_decision

router = APIRouter(prefix="/logins", tags=["logins"])


def _display_decision(event: LoginEvent, risk: Optional[RiskAssessment]) -> str:
    if not risk:
        return "FAILED" if not event.success else "NOT_ASSESSED"
    value = (risk.decision or "").strip().lower()
    return {"allow": "ALLOW", "mfa": "REQUIRE_MFA", "require_mfa": "REQUIRE_MFA", "block": "BLOCK"}.get(value, value.upper() or "NOT_ASSESSED")


@router.get("", response_model=LoginEventListResponse)
def list_login_events(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user_id: Optional[str] = None,
    success: Optional[bool] = None,
    search: Optional[str] = Query(None, max_length=200),
    risk_level: Optional[str] = Query(None, max_length=30),
    decision: Optional[str] = Query(None, max_length=30),
    is_simulated: Optional[bool] = None,
    sort_by: str = Query("created_at", max_length=40),
    sort_dir: str = Query("desc", max_length=4),
    db: Session = Depends(get_db_session),
    _auth=Depends(analyst_or_admin_required),
):
    """List paginated login events with optional filtering."""
    query = (
        db.query(
            LoginEvent,
            User.full_name.label("username"),
            User.email.label("user_email"),
            RiskAssessment,
        )
        .outerjoin(User, LoginEvent.user_id == User.id)
        .outerjoin(RiskAssessment, LoginEvent.id == RiskAssessment.login_event_id)
        .filter(LoginEvent.ledger_hidden == False)
    )

    if user_id:
        query = query.filter(LoginEvent.user_id == user_id)
    if success is not None:
        query = query.filter(LoginEvent.success == success)

    if search and search.strip():
        needle = f"%{search.strip()}%"
        query = query.filter(or_(
            User.full_name.ilike(needle),
            User.email.ilike(needle),
            LoginEvent.ip_address.ilike(needle),
            LoginEvent.fingerprint_hash.ilike(needle),
            LoginEvent.browser.ilike(needle),
            LoginEvent.os.ilike(needle),
            LoginEvent.device_category.ilike(needle),
            LoginEvent.user_agent.ilike(needle),
        ))
    if risk_level and risk_level.strip().lower() not in {"all", "any"}:
        query = query.filter(func.lower(RiskAssessment.risk_level) == risk_level.strip().lower())
    if decision and decision.strip().upper() not in {"ALL", "ANY"}:
        decision_key = decision.strip().lower()
        decision_key = {"require_mfa": "mfa", "failed": "failed", "not_assessed": "not_assessed"}.get(decision_key, decision_key)
        if decision_key == "failed":
            query = query.filter(RiskAssessment.id.is_(None), LoginEvent.success == False)
        elif decision_key == "not_assessed":
            query = query.filter(RiskAssessment.id.is_(None), LoginEvent.success == True)
        else:
            query = query.filter(func.lower(RiskAssessment.decision) == decision_key)
    if is_simulated is not None:
        query = query.filter(LoginEvent.is_simulated == is_simulated)

    total = query.count()
    total_pages = max(1, (total + page_size - 1) // page_size)

    sort_columns = {
        "created_at": LoginEvent.created_at,
        "timestamp": LoginEvent.created_at,
        "risk_score": RiskAssessment.risk_score,
        "risk_level": RiskAssessment.risk_level,
        "decision": RiskAssessment.decision,
        "username": User.full_name,
        "name": User.full_name,
        "user_email": User.email,
        "email": User.email,
        "ip_address": LoginEvent.ip_address,
        "device": LoginEvent.fingerprint_hash,
    }
    sort_column = sort_columns.get(sort_by.strip().lower(), LoginEvent.created_at)
    direction = sort_dir.strip().lower()
    sort_expression = sort_column.asc() if direction == "asc" else sort_column.desc()
    rows = (
        query.order_by(sort_expression.nullslast(), LoginEvent.created_at.desc(), LoginEvent.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    items = []
    for event, username, user_email, risk in rows:
        schema = LoginEventSchema.model_validate(event)
        items.append(schema.model_copy(update={
            "username": username,
            "user_email": user_email,
            "risk_score": risk.risk_score if risk else None,
            "risk_level": risk.risk_level if risk else None,
            "decision": _display_decision(event, risk),
        }))

    return LoginEventListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.delete("/{event_id}", status_code=204)
def remove_from_ledger(event_id: str, db: Session = Depends(get_db_session), actor=Depends(admin_required)):
    from app.services.audit_service import write_audit_log
    event = db.get(LoginEvent, event_id)
    if not event:
        raise ResourceNotFoundError("Login event not found")
    if not event.ledger_hidden:
        event.ledger_hidden = True
        db.query(User).filter(User.id == event.user_id, User.active_session_id == event.id).update({"active_session_id": "revoked"})
        write_audit_log(db, "LOGIN_REMOVED_FROM_LEDGER", user_id=actor["sub"], details={"event_id": event_id})
        db.commit()


@router.get("/{event_id}")
def get_login_event_detail(
    event_id: str,
    db: Session = Depends(get_db_session),
    _auth=Depends(analyst_or_admin_required),
):
    """Get full login event details including risk assessment."""
    row = (
        db.query(LoginEvent, User.full_name, User.email, RiskAssessment)
        .outerjoin(User, LoginEvent.user_id == User.id)
        .outerjoin(RiskAssessment, LoginEvent.id == RiskAssessment.login_event_id)
        .filter(LoginEvent.id == event_id)
        .first()
    )
    if not row:
        raise ResourceNotFoundError("Login event not found")
    event, username, user_email, risk = row

    import json
    from datetime import timezone
    risk_dict = None
    decision = _display_decision(event, risk)
    reason_list = []
    if risk:
        created_at_utc = risk.created_at
        if created_at_utc and created_at_utc.tzinfo is None:
            created_at_utc = created_at_utc.replace(tzinfo=timezone.utc)
        risk_dict = {
            "id": risk.id,
            "risk_score": risk.risk_score,
            "risk_level": risk.risk_level,
            "ml_anomaly_score": risk.ml_anomaly_score,
            "decision": risk.decision,
            "confidence": risk.confidence,
            "reasons": json.loads(risk.reasons) if risk.reasons else [],
            "features_snapshot": json.loads(risk.features_snapshot) if risk.features_snapshot else {},
            "created_at": created_at_utc.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if created_at_utc else None,
        }
        risk_dict["decision"] = decision
        reason_list = risk_dict["reasons"]
        risk_dict["explanation"] = explain_decision(decision, reason_list, event.failure_reason)

    evt_created_at = event.created_at
    if evt_created_at and evt_created_at.tzinfo is None:
        evt_created_at = evt_created_at.replace(tzinfo=timezone.utc)
    evt_created_at_str = evt_created_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if evt_created_at else None

    return {
        "event": {
            "id": event.id,
            "user_id": event.user_id,
            "username": username,
            "user_email": user_email,
            "ip_address": event.ip_address,
            "ip_source": getattr(event, "ip_source", "direct"),
            "ip_trust_status": getattr(event, "ip_trust_status", "verified"),
            "user_agent": event.user_agent,
            "fingerprint_hash": event.fingerprint_hash,
            "browser": getattr(event, "browser", "Unknown"),
            "browser_version": getattr(event, "browser_version", "0"),
            "os": getattr(event, "os", "Unknown"),
            "os_version": getattr(event, "os_version", "0"),
            "country": event.country,
            "region": event.region,
            "city": event.city,
            "latitude": event.latitude,
            "longitude": event.longitude,
            "geo_provider": getattr(event, "geo_provider", None),
            "geo_status": getattr(event, "geo_status", None),
            "isp": getattr(event, "isp", None),
            "asn": getattr(event, "asn", None),
            "success": event.success,
            "failure_reason": event.failure_reason,
            "mfa_required": event.mfa_required,
            "mfa_completed": event.mfa_completed,
            "mfa_phone_masked": getattr(event, "mfa_phone_masked", None),
            "mfa_delivery_status": getattr(event, "mfa_delivery_status", None),
            "device_category": getattr(event, "device_category", None),
            "is_vpn": getattr(event, "is_vpn", False),
            "vpn_status": getattr(event, "vpn_status", "not_detected"),
            "is_proxy": getattr(event, "is_proxy", False),
            "proxy_status": getattr(event, "proxy_status", "not_detected"),
            "is_tor": getattr(event, "is_tor", False),
            "tor_status": getattr(event, "tor_status", "not_detected"),
            "is_datacenter": getattr(event, "is_datacenter", False),
            "datacenter_status": getattr(event, "datacenter_status", "not_detected"),
            "prev_country": getattr(event, "prev_country", None),
            "prev_city": getattr(event, "prev_city", None),
            "geo_distance_km": getattr(event, "geo_distance_km", 0.0),
            "impossible_travel": getattr(event, "impossible_travel", False),
            "is_new_device": event.is_new_device,
            "is_new_ip": event.is_new_ip,
            "is_simulated": getattr(event, "is_simulated", False),
            "created_at": evt_created_at_str,
            "decision": decision,
            "risk_score": risk.risk_score if risk else None,
            "risk_level": risk.risk_level if risk else None,
            "explanation": explain_decision(decision, reason_list, event.failure_reason),
        },
        "username": username,
        "user_email": user_email,
        "risk_score": risk.risk_score if risk else None,
        "risk_level": risk.risk_level if risk else None,
        "decision": decision,
        "risk_assessment": risk_dict,
        "decision_explanation": explain_decision(decision, reason_list, event.failure_reason),
    }


@router.post("/{event_id}/refresh-ip")
def refresh_login_event_ip(
    event_id: str,
    db: Session = Depends(get_db_session),
    _auth=Depends(analyst_or_admin_required),
):
    """Re-query live IP intelligence bypassing cache for an audited login event."""
    event = db.query(LoginEvent).filter(LoginEvent.id == event_id).first()
    if not event:
        raise ResourceNotFoundError("Login event not found")

    from app.services.ip_intelligence_service import get_ip_intelligence
    fresh = get_ip_intelligence(
        event.ip_address,
        bypass_cache=True,
        is_simulation=getattr(event, "is_simulated", False),
    )

    event.country = fresh.country
    event.region = fresh.region
    event.city = fresh.city
    event.latitude = fresh.latitude
    event.longitude = fresh.longitude
    event.isp = fresh.isp
    event.asn = fresh.asn
    event.is_vpn = fresh.is_vpn
    event.vpn_status = fresh.vpn_status
    event.is_proxy = fresh.is_proxy
    event.proxy_status = fresh.proxy_status
    event.is_tor = fresh.is_tor
    event.tor_status = fresh.tor_status
    event.is_datacenter = fresh.is_datacenter
    event.datacenter_status = fresh.datacenter_status
    event.geo_provider = fresh.provider
    event.geo_status = fresh.geo_status

    db.add(event)
    db.commit()
    db.refresh(event)
    return {
        "message": "IP intelligence successfully refreshed",
        "event_id": event.id,
        "geo": fresh.to_dict(),
    }


@router.post("/simulate")
def simulate_login(
    body: SimulateLoginRequest,
    db: Session = Depends(get_db_session),
    _auth=Depends(analyst_or_admin_required),
):
    """
    Simulate a login event through the real pipeline without affecting user lockout states.
    Allows testing different IPs, user agents, and risk factors.
    """
    from app.core.config import settings
    if settings.APP_ENV == "production":
        raise ResourceNotFoundError("Simulator unavailable")
    email = body.email or "admin@ato-platform.com"
    if body.user_id:
        u = db.query(User).filter(User.id == body.user_id).first()
        if u:
            email = u.email
    password = body.password or "Admin@SecurePass123"
    if email.startswith("user") and password == "Admin@SecurePass123":
        password = "User@SecurePass123"

    import uuid
    ip_address = body.ip_address or "103.21.244.2"
    user_agent = body.user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0"
    device_fingerprint = getattr(body, "device_fingerprint", None)
    device_category = getattr(body, "device_category", None)

    if body.scenario in (1, "scenario_1", "normal", "normal_login"):
        ip_address = "103.21.244.2"
        user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        device_category = "desktop"
        device_fingerprint = "trusted_corporate_workstation_fp_001"
    elif body.scenario in (2, "scenario_2", "new_device"):
        ip_address = "103.21.244.2"
        user_agent = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1"
        device_category = "mobile"
        device_fingerprint = f"new_iphone_fp_{uuid.uuid4().hex[:12]}"
    elif body.scenario in (3, "scenario_3", "vpn", "vpn_location"):
        # Germany VPN datacenter IP
        ip_address = "185.220.101.4"
        user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0"
        device_category = "desktop"
        device_fingerprint = "trusted_corporate_workstation_fp_001"
    elif body.scenario in (4, "scenario_4", "suspicious_ato", "tor_ato", 7, "impossible_travel"):
        # Tor Exit Node with new Android device
        ip_address = "185.220.101.5"
        user_agent = "Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.6261.90 Mobile Safari/537.36"
        device_category = "mobile"
        device_fingerprint = f"attacker_tor_device_{uuid.uuid4().hex[:12]}"
    elif body.scenario in (6, "credential_stuffing"):
        ip_address = "185.220.101.5"
        user_agent = "curl/7.88.1"
        device_category = "desktop"

    result = process_login(
        db=db,
        email=email,
        password=password,
        ip_address=ip_address,
        user_agent=user_agent,
        device_fingerprint=device_fingerprint,
        device_category=device_category,
        ip_source="simulated",
        ip_trust_status="simulated",
        is_simulation=True,
    )
    return {
        "simulation": True,
        **result,
    }
