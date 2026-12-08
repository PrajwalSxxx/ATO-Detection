"""Rolling-window campaign detection. Mutations share the caller's transaction."""
from math import ceil
from datetime import datetime, timedelta, timezone
from sqlalchemy import func, insert, literal, or_, text
from app.models.campaign import CampaignAlert, CampaignAttempt, CampaignSource, FailedSignIn
from app.core.websocket_manager import ws_manager

WINDOW = timedelta(minutes=10)
THRESHOLD = 5


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def active_sources(db, ip, device, now, simulated=False):
    return (db.query(CampaignSource).join(CampaignAlert)
            .filter(CampaignAlert.simulated == simulated, CampaignSource.last_seen >= now - WINDOW,
                    or_((CampaignSource.kind == "ip") & (CampaignSource.value == ip),
                        (CampaignSource.kind == "device") & (CampaignSource.value == device)))
            .order_by(CampaignAlert.detected))


def record_failure(db, email, ip, fingerprint, reason, *, device_present=True, simulated=False, now=None):
    now = now or utc_now()
    keys = [("ip", ip)] if ip and ip != "unknown" else []
    if device_present:
        keys.append(("device", fingerprint))
    # Serialize detectors for shared sources across PostgreSQL workers.
    # SQLite serializes writers on the failure INSERT before we read the window.
    if db.get_bind().dialect.name == "postgresql":
        for kind, value in sorted(keys):
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                       {"key": f"{simulated}:{kind}:{value}"})
    failure = FailedSignIn(email=email.strip().casefold(), ip=ip, device=fingerprint,
                           at=now, reason=reason, simulated=simulated)
    db.add(failure)
    db.flush()
    sources = {(s.kind, s.value): s for s in active_sources(
        db, ip, fingerprint if device_present else None, now, simulated)}
    campaign_id = next((s.campaign_id for s in sources.values()), None)
    updated = set()
    for kind, value in keys:
        source = sources.get((kind, value))
        if source:
            candidates = db.query(FailedSignIn.id).filter_by(id=failure.id)
        else:
            window = db.query(FailedSignIn).filter(
                getattr(FailedSignIn, kind) == value, FailedSignIn.simulated == simulated,
                FailedSignIn.at.between(now - WINDOW, now))
            if window.with_entities(func.count(func.distinct(FailedSignIn.email))).scalar() < THRESHOLD:
                continue
            if not campaign_id:
                alert = CampaignAlert(detected=now, last_seen=now, simulated=simulated)
                db.add(alert)
                db.flush()
                campaign_id = alert.id
            source = CampaignSource(campaign_id=campaign_id, kind=kind, value=value)
            db.add(source)
            candidates = window.with_entities(FailedSignIn.id)
        source.last_seen = now
        db.get(CampaignAlert, source.campaign_id).last_seen = now
        db.flush()
        linked = db.query(CampaignAttempt.failure_id).filter(
            CampaignAttempt.campaign_id == source.campaign_id,
            CampaignAttempt.failure_id == FailedSignIn.id).exists()
        missing = candidates.filter(~linked).with_entities(literal(source.campaign_id), FailedSignIn.id)
        db.execute(insert(CampaignAttempt).from_select(["campaign_id", "failure_id"], missing.statement))
        updated.add(source.campaign_id)
        db.flush()
    return updated


def notify_campaigns(ids):
    for campaign_id in ids:
        ws_manager.broadcast_security_event({"type": "campaign_update", "campaign_id": campaign_id})


def password_delay(db, email, now):
    recent = (db.query(FailedSignIn.at).filter_by(email=email.casefold(), reason="invalid_password", simulated=False)
              .filter(FailedSignIn.at >= now - WINDOW).order_by(FailedSignIn.at.desc()).limit(7).all())
    if len(recent) < 3:
        return 0
    retry_at = recent[0].at + timedelta(seconds=5 * 2 ** (len(recent) - 3))
    return max(0, ceil((retry_at - now).total_seconds()))
