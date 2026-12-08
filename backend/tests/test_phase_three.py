import hashlib
from datetime import datetime, timezone
from types import SimpleNamespace
import uuid

import httpx
import pytest
from fastapi import HTTPException
from app.core.exceptions import MFAInvalidError

from app.api.routes import auth as auth_routes
from app.api.routes import users as users_routes
from app.core.security import start_session, verify_password
from app.models.account_security import LoginReview, PendingSessionMFA, SensitiveChange, UserTOTP
from app.models.login_event import LoginEvent
from app.models.risk import RiskAssessment
from app.models.user import User
from app.services import password_breach_service
from app.services.session_security_service import session_context_change_reason
from app.services.totp_service import encrypt_secret, make_totp, start_totp_login_challenge, verify_totp
from app.services.telemetry_service import parse_telemetry
from app.services.feature_service import FeatureVector


def test_hibp_uses_only_five_character_sha1_prefix_and_returns_match(monkeypatch):
    password = "A-new-unique-password-123!"
    digest = hashlib.sha1(password.encode()).hexdigest().upper()
    requested = {}

    class Response:
        text = f"{digest[5:]}:3\n{'A' * 35}:1"

        def raise_for_status(self):
            pass

    def fake_get(url, **kwargs):
        requested.update(url=url, **kwargs)
        return Response()

    monkeypatch.setattr(password_breach_service.httpx, "get", fake_get)
    assert password_breach_service.breached_password_count(password) == 3
    assert requested["url"] == f"https://api.pwnedpasswords.com/range/{digest[:5]}"
    assert password not in requested["url"]
    assert digest not in requested["url"]
    assert requested["headers"]["Add-Padding"] == "true"


def test_hibp_rejects_breached_password_and_fails_closed(monkeypatch):
    class Response:
        text = ""

        def raise_for_status(self):
            pass

    password = "Another-unique-password-42!"
    suffix = hashlib.sha1(password.encode()).hexdigest().upper()[5:]
    Response.text = f"{suffix}:27"
    monkeypatch.setattr(password_breach_service.httpx, "get", lambda *args, **kwargs: Response())
    with pytest.raises(HTTPException) as breached:
        password_breach_service.require_unbreached_password(password)
    assert breached.value.status_code == 422

    def offline(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(password_breach_service.httpx, "get", offline)
    with pytest.raises(HTTPException) as unavailable:
        password_breach_service.breached_password_count(password)
    assert unavailable.value.status_code == 503


def test_totp_rfc6238_vector_and_replay_protection(db_session):
    # RFC 6238 Appendix B, timestamp 59 seconds, SHA-1, 6 digits.
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert make_totp(secret, 59) == "287082"

    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    factor = UserTOTP(
        user_id=user.id,
        encrypted_secret=encrypt_secret(secret),
        confirmed_at=datetime.now(timezone.utc),
        last_accepted_step=-1,
    )
    db_session.add(factor)
    db_session.flush()
    code = make_totp(secret)
    verify_totp(db_session, user, code)
    db_session.commit()
    with pytest.raises(MFAInvalidError, match="already used"):
        verify_totp(db_session, user, code)


def test_session_context_detects_device_and_country_changes():
    user_agent = "TrustLeaf test browser"
    telemetry = parse_telemetry(user_agent, "device-a", "desktop")
    event = SimpleNamespace(fingerprint_hash=telemetry.fingerprint_hash, country="India")
    assert session_context_change_reason(event, user_agent, "device-a", "desktop", "India") is None
    assert session_context_change_reason(event, user_agent, "device-b", "desktop", "India") == "device_changed"
    assert session_context_change_reason(event, user_agent, "device-a", "desktop", "Japan") == "country_changed"


def test_me_revokes_session_and_marks_step_up_when_device_changes(client, db_session):
    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    event_id = str(uuid.uuid4())
    user_agent = "TrustLeaf browser"
    telemetry = parse_telemetry(user_agent, "device-a", "desktop")
    event = LoginEvent(
        id=event_id,
        user_id=user.id,
        ip_address="127.0.0.1",
        user_agent=user_agent,
        fingerprint_hash=telemetry.fingerprint_hash,
        success=True,
        mfa_completed=True,
    )
    db_session.add(event)
    token = start_session(user, event_id)
    db_session.commit()

    response = client.get(
        "/api/auth/me",
        headers={
            "Authorization": f"Bearer {token}",
            "User-Agent": user_agent,
            "X-Device-Fingerprint": "device-b",
            "X-Device-Category": "desktop",
        },
    )
    assert response.status_code == 401
    assert db_session.get(PendingSessionMFA, user.id).reason == "device_changed"
    assert user.active_session_id == "revoked"


def test_sensitive_password_change_requires_mfa_and_updates_only_after_verification(
    client, db_session, user_headers, monkeypatch
):
    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    user.phone_number = "+919876543210"
    user.phone_verified = True
    db_session.commit()
    monkeypatch.setattr(auth_routes, "require_unbreached_password", lambda _password: None)

    challenge = client.post(
        "/api/auth/account/mfa-challenge",
        json={"action": "change_password"},
        headers=user_headers,
    )
    assert challenge.status_code == 200
    challenge_data = challenge.json()
    assert challenge_data["delivery_channel"] == "sms"

    new_password = "New-Trusted-Passphrase-2026!"
    updated = client.post(
        "/api/auth/account/confirm-change",
        json={
            "login_event_id": challenge_data["login_event_id"],
            "otp": challenge_data["dev_otp"],
            "new_password": new_password,
        },
        headers=user_headers,
    )
    assert updated.status_code == 200, updated.text
    assert verify_password(new_password, user.hashed_password)
    assert db_session.get(SensitiveChange, challenge_data["login_event_id"]) is None


def test_admin_password_update_route_requires_its_own_mfa_challenge(
    client, db_session, admin_headers, monkeypatch
):
    admin = db_session.query(User).filter_by(email="admin@ato-platform.com").one()
    admin.phone_number = "+919812345678"
    admin.phone_verified = True
    target = db_session.query(User).filter_by(email="testuser@test.com").one()
    original_hash = target.hashed_password
    db_session.commit()
    monkeypatch.setattr(users_routes, "require_unbreached_password", lambda _password: None)

    new_password = "Admin-reset-new-passphrase-2026!"
    denied = client.patch(
        f"/api/users/{target.id}",
        json={"password": new_password},
        headers=admin_headers,
    )
    assert denied.status_code == 403
    assert target.hashed_password == original_hash

    challenge = client.post(
        "/api/auth/account/mfa-challenge",
        json={"action": "change_password"},
        headers=admin_headers,
    )
    assert challenge.status_code == 200, challenge.text
    challenge_data = challenge.json()
    updated = client.patch(
        f"/api/users/{target.id}",
        json={
            "password": new_password,
            "mfa_event_id": challenge_data["login_event_id"],
            "otp": challenge_data["dev_otp"],
            "method": "sms",
        },
        headers=admin_headers,
    )
    assert updated.status_code == 200, updated.text
    assert verify_password(new_password, target.hashed_password)
    assert target.active_session_id == "revoked"


def test_authenticator_enrollment_requires_sms_then_confirms_totp(client, db_session, user_headers):
    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    user.phone_number = "+919876543210"
    user.phone_verified = True
    db_session.commit()

    challenge = client.post(
        "/api/auth/account/mfa-challenge",
        json={"action": "enable_totp"},
        headers=user_headers,
    )
    assert challenge.status_code == 200, challenge.text
    change = challenge.json()
    setup = client.post(
        "/api/auth/account/confirm-change",
        json={"login_event_id": change["login_event_id"], "otp": change["dev_otp"]},
        headers=user_headers,
    )
    assert setup.status_code == 200, setup.text
    setup_data = setup.json()
    assert setup_data["provisioning_uri"].startswith("otpauth://totp/")
    assert "issuer=TrustLeaf" in setup_data["provisioning_uri"]

    enabled = client.post(
        "/api/auth/totp/confirm",
        json={"otp": make_totp(setup_data["secret"])},
        headers=user_headers,
    )
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["enabled"] is True
    assert db_session.get(UserTOTP, user.id).confirmed_at is not None


def test_phone_change_verifies_old_and_new_mobile_numbers(client, db_session, user_headers):
    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    user.phone_number = "+919876543210"
    user.phone_verified = True
    db_session.commit()

    started = client.post(
        "/api/auth/account/mfa-challenge",
        json={"action": "change_phone", "new_phone": "+919999887766"},
        headers=user_headers,
    )
    assert started.status_code == 200, started.text
    challenge = started.json()
    verified_old = client.post(
        "/api/auth/account/confirm-change",
        json={"login_event_id": challenge["login_event_id"], "otp": challenge["dev_otp"]},
        headers=user_headers,
    )
    assert verified_old.status_code == 200, verified_old.text
    next_code = verified_old.json()["dev_otp"]
    verified_new = client.post(
        "/api/auth/account/verify-new-phone",
        json={"login_event_id": challenge["login_event_id"], "otp": next_code},
        headers=user_headers,
    )
    assert verified_new.status_code == 200, verified_new.text
    assert user.phone_number == "+919999887766"
    assert user.phone_verified is True


def test_login_mfa_accepts_totp_and_creates_login_review(client, db_session):
    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    event_id = str(uuid.uuid4())
    event = LoginEvent(
        id=event_id,
        user_id=user.id,
        ip_address="127.0.0.1",
        success=False,
        mfa_required=True,
    )
    db_session.add(event)
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    db_session.add(UserTOTP(
        user_id=user.id,
        encrypted_secret=encrypt_secret(secret),
        confirmed_at=datetime.now(timezone.utc),
        last_accepted_step=-1,
    ))
    db_session.add(RiskAssessment(
        user_id=user.id,
        login_event_id=event_id,
        risk_score=45,
        risk_level="medium",
        decision="mfa",
    ))
    start_totp_login_challenge(db_session, user, event_id)
    db_session.commit()

    response = client.post(
        "/api/auth/mfa/verify",
        json={"login_event_id": event_id, "otp": make_totp(secret), "method": "totp"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["login_confirmation_required"] is True
    assert db_session.get(LoginReview, event_id).status == "pending"


def test_was_this_you_no_revokes_the_current_session(client, db_session):
    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    event_id = str(uuid.uuid4())
    event = LoginEvent(
        id=event_id,
        user_id=user.id,
        ip_address="203.0.113.20",
        country="India",
        success=True,
        mfa_required=True,
        mfa_completed=True,
    )
    db_session.add(event)
    db_session.add(LoginReview(login_event_id=event_id, user_id=user.id, status="pending"))
    token = start_session(user, event_id)
    db_session.commit()

    response = client.post(
        "/api/auth/me/login-review",
        json={"event_id": event_id, "was_you": False},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["session_ended"] is True
    assert user.active_session_id == "revoked"
    assert db_session.get(LoginReview, event_id).status == "denied"


def test_pending_session_context_change_forces_mfa_on_next_login(db_session, monkeypatch):
    from app.services import auth_service

    user = db_session.query(User).filter_by(email="testuser@test.com").one()
    db_session.add(PendingSessionMFA(user_id=user.id, reason="device_changed"))
    db_session.commit()

    empty_features = FeatureVector(
        failed_attempts_15min=0, failed_attempts_1h=0,
        is_new_device=0, is_new_ip=0, is_new_ip_subnet=0,
        login_hour_sin=0.0, login_hour_cos=0.0, is_unusual_hour=0,
        logins_last_hour=0, logins_last_24h=0, seconds_since_last_login_log=60.0,
        geo_distance_km=0.0, country_changed=0, impossible_travel_flag=0,
        browser_changed=0, os_changed=0, ua_rarity_score=0.0,
        deviation_from_baseline=0.0,
        current_country="India", current_city="Pune", current_ip="127.0.0.1",
    )
    monkeypatch.setattr(auth_service, "get_geo", lambda *_args, **_kwargs: {"country": "India", "city": "Pune", "provider": "mock", "geo_status": "simulated"})
    monkeypatch.setattr(auth_service, "get_or_create_device", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(auth_service, "compute_features", lambda *_args, **_kwargs: empty_features)
    monkeypatch.setattr(auth_service.model_registry, "model_loaded", False)

    result = auth_service.process_login(
        db_session,
        user.email,
        "User@SecurePass123",
        "127.0.0.1",
        "TrustLeaf test browser",
        device_fingerprint="device-a",
    )
    assert result["decision"] == "mfa"
    assert result["mfa_required"] is True
    event = db_session.get(LoginEvent, result["login_event_id"])
    assert event.mfa_required is True
    assert event.success is False
