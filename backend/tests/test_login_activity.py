from datetime import datetime, timezone

from app.models.login_event import LoginEvent
from app.models.risk import RiskAssessment
from app.models.user import User


def _add_event(db, user, *, ip, fingerprint, success, score=None, level=None, decision=None, simulated=False):
    event = LoginEvent(
        user_id=user.id,
        ip_address=ip,
        fingerprint_hash=fingerprint,
        browser="Test Browser",
        os="Test OS",
        success=success,
        is_simulated=simulated,
        created_at=datetime.now(timezone.utc),
    )
    db.add(event)
    db.flush()
    if decision:
        db.add(RiskAssessment(
            user_id=user.id,
            login_event_id=event.id,
            risk_score=score,
            risk_level=level,
            decision=decision,
            reasons="[]",
        ))
    return event


def test_login_list_joins_identity_risk_and_marks_unassessed_failure(client, db_session, admin_headers):
    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    user.full_name = "Jordan Employee"
    assessed = _add_event(
        db_session, user, ip="198.51.100.71", fingerprint="device-search-123",
        success=False, score=82, level="high", decision="mfa", simulated=True,
    )
    failed = _add_event(
        db_session, user, ip="198.51.100.72", fingerprint="wrong-password-device",
        success=False,
    )
    db_session.commit()

    response = client.get("/api/logins?page_size=100", headers=admin_headers)
    assert response.status_code == 200
    events = {event["id"]: event for event in response.json()["items"]}
    assert events[assessed.id]["username"] == "Jordan Employee"
    assert events[assessed.id]["user_email"] == user.email
    assert events[assessed.id]["risk_score"] == 82
    assert events[assessed.id]["risk_level"] == "high"
    assert events[assessed.id]["decision"] == "REQUIRE_MFA"
    assert events[failed.id]["risk_score"] is None
    assert events[failed.id]["risk_level"] is None
    assert events[failed.id]["decision"] == "FAILED"


def test_login_list_search_filters_decisions_and_sorting(client, db_session, admin_headers):
    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    user.full_name = "Morgan Searchable"
    mfa = _add_event(
        db_session, user, ip="203.0.113.15", fingerprint="unique-fingerprint-xyz",
        success=False, score=67, level="medium", decision="mfa", simulated=True,
    )
    block = _add_event(
        db_session, user, ip="203.0.113.16", fingerprint="second-fingerprint",
        success=False, score=91, level="high", decision="block",
    )
    db_session.commit()

    by_name = client.get("/api/logins?search=Morgan%20Searchable", headers=admin_headers).json()
    assert {item["id"] for item in by_name["items"]} == {mfa.id, block.id}
    by_email = client.get("/api/logins?search=testuser%40test.com", headers=admin_headers).json()
    assert len(by_email["items"]) == 2
    by_ip = client.get("/api/logins?search=203.0.113.16", headers=admin_headers).json()
    assert [item["id"] for item in by_ip["items"]] == [block.id]
    by_device = client.get("/api/logins?search=unique-fingerprint-xyz", headers=admin_headers).json()
    assert [item["id"] for item in by_device["items"]] == [mfa.id]

    mfa_filter = client.get("/api/logins?decision=REQUIRE_MFA", headers=admin_headers).json()
    assert [item["id"] for item in mfa_filter["items"]] == [mfa.id]
    high_filter = client.get("/api/logins?risk_level=HIGH", headers=admin_headers).json()
    assert [item["id"] for item in high_filter["items"]] == [block.id]
    simulated_filter = client.get("/api/logins?is_simulated=true", headers=admin_headers).json()
    assert [item["id"] for item in simulated_filter["items"]] == [mfa.id]
    sorted_rows = client.get("/api/logins?sort_by=risk_score&sort_dir=asc", headers=admin_headers).json()["items"]
    assert [item["id"] for item in sorted_rows[:2]] == [mfa.id, block.id]


def test_login_detail_returns_joined_name_email_and_risk_fields(client, db_session, admin_headers):
    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    user.full_name = "Taylor Analyst"
    event = _add_event(
        db_session, user, ip="192.0.2.25", fingerprint="detail-fingerprint",
        success=True, score=15, level="low", decision="allow",
    )
    db_session.commit()

    response = client.get(f"/api/logins/{event.id}", headers=admin_headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["username"] == payload["event"]["username"] == "Taylor Analyst"
    assert payload["user_email"] == payload["event"]["user_email"] == user.email
    assert payload["risk_score"] == payload["event"]["risk_score"] == 15
    assert payload["risk_level"] == payload["event"]["risk_level"] == "low"
    assert payload["decision"] == payload["event"]["decision"] == "ALLOW"
