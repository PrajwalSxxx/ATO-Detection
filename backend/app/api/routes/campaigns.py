"""Analyst campaign timeline and isolated synthetic scenario."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timezone
from uuid import uuid4
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.dependencies import analyst_or_admin_required, get_db_session
from app.core.exceptions import ResourceNotFoundError
from app.models.campaign import CampaignAlert, CampaignAttempt, CampaignSource, FailedSignIn
from app.models.user import User
from app.services.campaign_service import notify_campaigns, record_failure
from app.services.decision_explanation import explain_decision
from app.services.geo_service import get_geo
from app.services.ip_intelligence_service import is_private_or_local

router = APIRouter(prefix="/campaigns", tags=["campaigns"], dependencies=[Depends(analyst_or_admin_required)])


@router.get("")
def campaigns(db: Session = Depends(get_db_session)):
    result = []
    alerts = db.query(CampaignAlert).order_by(CampaignAlert.last_seen.desc()).limit(50).all()

    # A bounded number of live lookups keeps the campaign view responsive. Only
    # provider-confirmed coordinates are plotted; mock/simulation locations are
    # deliberately excluded from the live map.
    source_rows = []
    for alert in alerts:
        source_rows.extend(db.query(CampaignSource).filter_by(campaign_id=alert.id).all())
    ip_values = list(dict.fromkeys(source.value for source in source_rows if source.kind == "ip"))
    local_ips = [ip for ip in ip_values if is_private_or_local(ip)]
    live_ips = [ip for ip in ip_values if not is_private_or_local(ip)][:8]
    geo_by_ip = {
        ip: {"geo_status": "local_network", "country": "Local Network", "city": "Private / Local"}
        for ip in local_ips
    }
    if live_ips:
        workers = min(4, len(live_ips))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {ip: pool.submit(get_geo, ip) for ip in live_ips}
            for ip, future in futures.items():
                try:
                    geo_by_ip[ip] = future.result(timeout=6)
                except Exception:
                    geo_by_ip[ip] = {"geo_status": "unavailable", "country": "Lookup unavailable"}

    for alert in alerts:
        attempts_query = (db.query(FailedSignIn).join(CampaignAttempt)
                          .filter(CampaignAttempt.campaign_id == alert.id))
        sources = db.query(CampaignSource).filter_by(campaign_id=alert.id).all()
        account_rows = attempts_query.with_entities(FailedSignIn.email).distinct().order_by(FailedSignIn.email).all()
        emails = [row[0] for row in account_rows]
        normalized_emails = {email.casefold() for email in emails}
        known_users = {}
        if normalized_emails:
            for account in db.query(User).filter(func.lower(User.email).in_(normalized_emails)).all():
                known_users[account.email.casefold()] = account
        counts = dict(
            attempts_query.with_entities(FailedSignIn.email, func.count(FailedSignIn.id))
            .group_by(FailedSignIn.email).all()
        )
        source_data = []
        for source in sources:
            geo = geo_by_ip.get(source.value) if source.kind == "ip" else None
            if alert.simulated and source.kind == "ip":
                geo = {"geo_status": "simulated", "country": "Simulated source (no real location)"}
            elif source.kind == "ip" and source.value not in geo_by_ip:
                geo = {"geo_status": "not_looked_up"}
            location = {
                "country": geo.get("country") if geo else None,
                "city": geo.get("city") if geo else None,
                "geo_status": geo.get("geo_status") if geo else None,
            }
            if geo and geo.get("geo_status") == "success":
                lat, lon = geo.get("latitude"), geo.get("longitude")
                if (isinstance(lat, (int, float)) and isinstance(lon, (int, float))
                        and -90 <= lat <= 90 and -180 <= lon <= 180 and (lat != 0 or lon != 0)):
                    location.update({"latitude": lat, "longitude": lon})
            source_data.append({"kind": source.kind, "value": source.value, **location})

        affected_accounts = []
        for email in emails:
            known_user = known_users.get(email.casefold())
            affected_accounts.append({
                "email": email,
                "user_id": known_user.id if known_user else None,
                "known_account": known_user is not None,
                "attempts": counts.get(email, 0),
            })
        failures = attempts_query.order_by(FailedSignIn.at.desc(), FailedSignIn.id.desc()).limit(50).all()
        result.append({
            "id": alert.id, "simulated": alert.simulated,
            "detected": alert.detected.replace(tzinfo=timezone.utc),
            "sources": source_data,
            "accounts": emails,
            "affected_accounts": affected_accounts,
            "timeline": [{
                "id": f.id, "email": f.email, "ip": f.ip, "reason": f.reason,
                "explanation": explain_decision("block", failure_reason=f.reason),
                "at": f.at.replace(tzinfo=timezone.utc),
            } for f in failures],
        })
    return result


@router.post("/simulate")
def simulate_campaign(db: Session = Depends(get_db_session)):
    if settings.APP_ENV == "production":
        raise ResourceNotFoundError("Simulator unavailable")
    run = uuid4().hex
    ip = f"2001:db8::{run[:4]}:{run[4:8]}"
    updates = set()
    for index in range(6):
        updates.update(record_failure(db, f"demo-{index+1}@example.invalid", ip, run,
                                      "invalid_password", simulated=True))
    db.commit()
    notify_campaigns(updates)
    return {"campaign_ids": sorted(updates), "failures": 6}
