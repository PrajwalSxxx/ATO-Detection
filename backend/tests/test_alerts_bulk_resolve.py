import json
from datetime import datetime, timedelta, timezone

from app.core.security import create_access_token
from app.models.alert import SecurityAlert
from app.models.audit import AuditLog
from app.models.user import User


def _alert(db, user, *, status, severity, created_at):
    alert = SecurityAlert(
        user_id=user.id,
        alert_type="TEST_ALERT",
        severity=severity,
        title=f"{severity} test alert",
        status=status,
        created_at=created_at,
        updated_at=created_at,
    )
    db.add(alert)
    db.flush()
    return alert


def test_resolve_all_sets_resolution_fields_audits_count_and_keeps_newer_alert(
    client, db_session, admin_headers
):
    admin = db_session.query(User).filter_by(email="admin@ato-platform.com").one()
    now = datetime.now(timezone.utc)
    old_open = _alert(db_session, admin, status="open", severity="high", created_at=now - timedelta(minutes=4))
    old_investigating = _alert(db_session, admin, status="investigating", severity="critical", created_at=now - timedelta(minutes=3))
    already_resolved = _alert(db_session, admin, status="resolved", severity="low", created_at=now - timedelta(minutes=2))
    newer = _alert(db_session, admin, status="open", severity="critical", created_at=now + timedelta(minutes=5))
    db_session.commit()

    response = client.post("/api/alerts/resolve-all", headers=admin_headers)
    assert response.status_code == 200
    result = response.json()
    assert result["resolved_count"] == 2
    assert result["open_count"] == 1
    assert result["investigating_count"] == 1
    assert result["remaining_count"] == 1
    assert result["remaining_critical"] == 1

    db_session.expire_all()
    assert db_session.get(SecurityAlert, old_open.id).status == "resolved"
    assert db_session.get(SecurityAlert, old_open.id).resolved_by == admin.id
    assert db_session.get(SecurityAlert, old_open.id).resolved_at is not None
    assert db_session.get(SecurityAlert, old_open.id).resolution_note == "Bulk resolved"
    assert db_session.get(SecurityAlert, old_investigating.id).status == "resolved"
    assert db_session.get(SecurityAlert, already_resolved.id).status == "resolved"
    assert db_session.get(SecurityAlert, newer.id).status == "open"
    assert db_session.query(SecurityAlert).count() == 4

    audits = db_session.query(AuditLog).filter_by(action="ALERTS_BULK_RESOLVED").all()
    assert len(audits) == 1
    assert json.loads(audits[0].details)["resolved_count"] == 2

    count = client.get("/api/alerts/count/unresolved", headers=admin_headers).json()
    assert count == {"count": 1, "high": 0, "critical": 1}


def test_resolve_all_allows_analysts_and_rejects_standard_users(client, db_session, user_headers):
    analyst = User(
        email="phase4-analyst@example.com",
        hashed_password="not-used-in-this-test",
        full_name="Phase Four Analyst",
        role="analyst",
        is_active=True,
    )
    db_session.add(analyst)
    db_session.commit()
    analyst_headers = {"Authorization": f"Bearer {create_access_token({'sub': analyst.id, 'email': analyst.email, 'role': 'analyst'})}"}

    assert client.post("/api/alerts/resolve-all", headers=user_headers).status_code == 403
    response = client.post("/api/alerts/resolve-all", headers=analyst_headers)
    assert response.status_code == 200
    assert response.json()["resolved_count"] == 0
    assert len(db_session.query(AuditLog).filter_by(action="ALERTS_BULK_RESOLVED").all()) == 1
