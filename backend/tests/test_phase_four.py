import json
from datetime import datetime, timezone

import pytest

from app.models.login_event import LoginEvent
from app.models.risk import RiskAssessment
from app.models.user import User
from app.services.campaign_service import record_failure
from app.services.decision_explanation import explain_decision


@pytest.mark.parametrize(
    ("decision", "reasons", "failure_reason", "expected"),
    [
        ("allow", [], None, "allowed this sign-in"),
        ("mfa", [{"factor": "new_device"}], None, "additional verification"),
        ("block", [{"factor": "vpn_detected"}], None, "possible VPN"),
        ("block", [], "invalid_password", "password check failed"),
    ],
)
def test_plain_language_decision_explanations(decision, reasons, failure_reason, expected):
    assert expected in explain_decision(decision, reasons, failure_reason)


def test_campaign_response_includes_known_and_unknown_targets_and_verified_geo(
    client, db_session, admin_headers, monkeypatch
):
    from app.api.routes import campaigns as campaigns_route

    monkeypatch.setattr(campaigns_route, "get_geo", lambda _ip: {
        "geo_status": "success", "provider": "ip-api", "city": "Bengaluru",
        "country": "India", "latitude": 12.97, "longitude": 77.59,
    })
    targets = ["testuser@test.com"] + [f"unknown-{index}@example.invalid" for index in range(4)]
    for email in targets:
        record_failure(db_session, email, "8.8.8.8", "shared-campaign-device", "invalid_password")
    db_session.commit()

    response = client.get("/api/campaigns", headers=admin_headers)
    assert response.status_code == 200
    campaign = response.json()[0]
    accounts = {account["email"]: account for account in campaign["affected_accounts"]}
    assert accounts["testuser@test.com"]["known_account"] is True
    assert accounts["testuser@test.com"]["user_id"]
    assert accounts["unknown-0@example.invalid"]["known_account"] is False
    ip_source = next(source for source in campaign["sources"] if source["kind"] == "ip")
    assert (ip_source["latitude"], ip_source["longitude"]) == (12.97, 77.59)
    assert campaign["timeline"][0]["explanation"] == "The password check failed, so no session was granted."


def test_campaign_map_does_not_plot_simulated_provider_coordinates(client, admin_headers, monkeypatch):
    from app.api.routes import campaigns as campaigns_route

    monkeypatch.setattr(campaigns_route, "get_geo", lambda _ip: {
        "geo_status": "simulated", "country": "Invented demo country",
        "latitude": 12.97, "longitude": 77.59,
    })
    result = client.post("/api/campaigns/simulate", headers=admin_headers)
    assert result.status_code == 200
    response = client.get("/api/campaigns", headers=admin_headers)
    campaign = response.json()[0]
    ip_source = next(source for source in campaign["sources"] if source["kind"] == "ip")
    assert ip_source["geo_status"] == "simulated"
    assert "latitude" not in ip_source and "longitude" not in ip_source


def test_user_incident_timeline_explains_login_and_includes_failed_attempt(client, db_session, admin_headers):
    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    event = LoginEvent(
        user_id=user.id, ip_address="203.0.113.11", success=False,
        mfa_required=True, country="India", city="Bengaluru",
    )
    db_session.add(event)
    db_session.flush()
    db_session.add(RiskAssessment(
        user_id=user.id, login_event_id=event.id, risk_score=48, risk_level="medium",
        decision="mfa", reasons=json.dumps([{"factor": "new_device", "points": 15}]),
    ))
    record_failure(db_session, user.email, "203.0.113.11", "known-user-device", "invalid_password")
    db_session.commit()

    response = client.get(f"/api/users/{user.id}/timeline", headers=admin_headers)
    assert response.status_code == 200
    payload = response.json()
    login = next(item for item in payload["events"] if item["type"] == "login")
    failure = next(item for item in payload["events"] if item["type"] == "failed_login")
    assert "additional verification" in login["explanation"]
    assert "previously seen" in login["explanation"]
    assert "password check failed" in failure["explanation"]


def test_login_event_detail_and_dashboard_include_explanations(client, db_session, admin_headers):
    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    event = LoginEvent(user_id=user.id, ip_address="198.51.100.4", success=True)
    db_session.add(event)
    db_session.flush()
    db_session.add(RiskAssessment(
        user_id=user.id, login_event_id=event.id, risk_score=20, risk_level="low",
        decision="allow", reasons=json.dumps([{"factor": "trust_reduction", "points": -5}]),
    ))
    db_session.commit()

    detail = client.get(f"/api/logins/{event.id}", headers=admin_headers)
    assert detail.status_code == 200
    assert "allowed this sign-in" in detail.json()["decision_explanation"]
    assert detail.json()["event"]["explanation"] == detail.json()["decision_explanation"]

    overview = client.get("/api/dashboard/overview", headers=admin_headers)
    assert overview.status_code == 200
    recent = next(item for item in overview.json()["recent_events"] if item["id"] == event.id)
    assert "allowed this sign-in" in recent["explanation"]

    live = client.get("/api/dashboard/live-events", headers=admin_headers)
    assert live.status_code == 200
    live_event = next(item for item in live.json() if item["event_id"] == event.id)
    assert "allowed this sign-in" in live_event["risk"]["explanation"]


def test_user_timeline_requires_analyst_or_admin(client, db_session, user_headers):
    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    assert client.get(f"/api/users/{user.id}/timeline", headers=user_headers).status_code == 403
