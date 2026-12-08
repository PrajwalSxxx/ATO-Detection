"""Analyst campaign timeline and isolated synthetic scenario."""
from datetime import timezone
from uuid import uuid4
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.dependencies import analyst_or_admin_required, get_db_session
from app.core.exceptions import ResourceNotFoundError
from app.models.campaign import CampaignAlert, CampaignAttempt, CampaignSource, FailedSignIn
from app.services.campaign_service import notify_campaigns, record_failure

router = APIRouter(prefix="/campaigns", tags=["campaigns"], dependencies=[Depends(analyst_or_admin_required)])


@router.get("")
def campaigns(db: Session = Depends(get_db_session)):
    result = []
    for alert in db.query(CampaignAlert).order_by(CampaignAlert.last_seen.desc()).limit(50):
        attempts = (db.query(FailedSignIn).join(CampaignAttempt)
                    .filter(CampaignAttempt.campaign_id == alert.id))
        sources = db.query(CampaignSource).filter_by(campaign_id=alert.id)
        result.append({
            "id": alert.id, "simulated": alert.simulated,
            "detected": alert.detected.replace(tzinfo=timezone.utc),
            "sources": [{"kind": s.kind, "value": s.value} for s in sources],
            "accounts": [s.email for s in attempts.with_entities(FailedSignIn.email).distinct().order_by(FailedSignIn.email)],
            "timeline": [{"id": f.id, "email": f.email, "ip": f.ip, "reason": f.reason,
                          "at": f.at.replace(tzinfo=timezone.utc)}
                         for f in attempts.order_by(FailedSignIn.at.desc(), FailedSignIn.id.desc()).limit(50)],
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
