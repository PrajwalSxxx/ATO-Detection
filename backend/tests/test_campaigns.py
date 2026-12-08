from datetime import timedelta
from fastapi import HTTPException
import pytest
from app.models.campaign import CampaignAlert, FailedSignIn
from app.models.user import User
from app.services.campaign_service import record_failure, active_sources, utc_now, password_delay
from app.services.auth_service import process_login
from app.core.exceptions import InvalidCredentialsError
from app.services.telemetry_service import parse_telemetry


@pytest.mark.parametrize("same_device", [False, True])
def test_distinct_window_and_expiry(db_session, same_device):
    db = db_session
    now = utc_now()
    def failure(index, email, when):
        ip = f"192.0.2.{index}" if same_device else "192.0.2.1"
        device = "shared" if same_device else str(index)
        return record_failure(db, email, ip, device, "invalid_password", now=when)

    failure(1, "expired@example.invalid", now - timedelta(minutes=11))
    for i in range(4):
        assert not failure(i, f"{i}@example.invalid", now)
    assert not failure(0, "0@EXAMPLE.INVALID", now)
    assert failure(4, "4@example.invalid", now)
    assert failure(5, "5@example.invalid", now)
    assert db.query(CampaignAlert).count() == 1
    assert not active_sources(db, "192.0.2.1", "shared", now + timedelta(minutes=11)).first()


def test_synthetic_scenario(client, db_session, admin_headers, user_headers):
    assert client.post("/api/campaigns/simulate", headers=user_headers).status_code == 403
    result = client.post("/api/campaigns/simulate", headers=admin_headers)
    assert result.status_code == 200
    assert len(result.json()["campaign_ids"]) == 1
    alert, = client.get("/api/campaigns", headers=admin_headers).json()
    assert alert["simulated"] and len(alert["accounts"]) == len(alert["timeline"]) == 6
    src = {s["kind"]: s["value"] for s in alert["sources"]}
    assert not active_sources(db_session, src["ip"], src["device"], utc_now()).first()


def test_cooldown_expires_and_unknown_is_recorded(db_session):
    db = db_session
    email = "missing@example.invalid"
    with pytest.raises(InvalidCredentialsError):
        process_login(db, email, "test-only", "192.0.2.1", "Test", device_fingerprint="fp")
    failure = db.query(FailedSignIn).one()
    assert failure.email == email and failure.device and failure.at and failure.ip == "192.0.2.1"
    user = db.query(User).filter_by(email="testuser@test.com").one()
    for _ in range(3):
        with pytest.raises(InvalidCredentialsError):
            process_login(db, user.email, "test-only", "192.0.2.1", "Test")
    with pytest.raises(HTTPException) as delayed:
        process_login(db, user.email, "test-only", "192.0.2.1", "Test")
    assert delayed.value.status_code == 429
    assert not user.is_locked
    assert password_delay(db, user.email, utc_now())
    assert not password_delay(db, user.email, utc_now() + timedelta(seconds=6))


def test_campaign_overrides_allow(db_session, monkeypatch):
    from types import SimpleNamespace
    from app.services import auth_service
    db = db_session
    fingerprint = parse_telemetry("Test", "shared").fingerprint_hash
    for i in range(5):
        record_failure(db, f"{i}@example.invalid", f"192.0.2.{i}", fingerprint, "invalid_password")
    monkeypatch.setattr(auth_service, "compute_risk_score", lambda *_: SimpleNamespace(
        decision="allow", score=0, level="low", confidence=1, reasons=[]))
    result = process_login(db, "testuser@test.com", "User@SecurePass123", "192.0.2.15", "Test", "shared")
    assert result["mfa_required"] and not result.get("access_token")
