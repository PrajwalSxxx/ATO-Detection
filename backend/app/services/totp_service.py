"""TOTP secret encryption and RFC 6238 verification."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import MFAInvalidError, AccountLockedError
from app.models.account_security import UserTOTP
from app.models.ml_model import MFAVerification
from app.models.user import User
from app.utils.otp_utils import generate_otp

ISSUER = "TrustLeaf"


def _fernet():
    material = settings.TOTP_ENCRYPTION_KEY or settings.SECRET_KEY
    key = hashlib.sha256(("TrustLeaf TOTP:" + material).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_secret(secret):
    return _fernet().encrypt(secret.encode()).decode()


def decrypt_secret(encrypted):
    try:
        return _fernet().decrypt(encrypted.encode()).decode()
    except InvalidToken as exc:
        raise RuntimeError("TOTP secret cannot be decrypted with the configured signing key") from exc


def make_totp(secret, timestamp=None):
    counter = int((time.time() if timestamp is None else timestamp) // 30)
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def provisioning_uri(secret, email):
    return (f"otpauth://totp/{quote(ISSUER + ':' + email)}?secret={secret}"
            f"&issuer={quote(ISSUER)}&algorithm=SHA1&digits=6&period=30")


def start_totp_login_challenge(db: Session, user: User, login_event_id: str, purpose="login_mfa"):
    db.query(MFAVerification).filter(
        MFAVerification.user_id == user.id,
        MFAVerification.purpose == purpose,
        MFAVerification.is_used.is_(False),
        MFAVerification.is_expired.is_(False),
    ).update({"is_expired": True})
    _, otp_hash = generate_otp()
    now = time.time()
    from datetime import datetime, timedelta, timezone
    expiry = datetime.fromtimestamp(now, timezone.utc) + timedelta(minutes=settings.MFA_OTP_EXPIRE_MINUTES)
    db.add(MFAVerification(
        user_id=user.id, login_event_id=login_event_id, otp_hash=otp_hash,
        attempts=0, is_used=False, is_expired=False, expires_at=expiry,
        last_sent_at=datetime.fromtimestamp(now, timezone.utc),
        delivery_channel="totp", delivery_status="available",
        phone_number_masked="Authenticator app", purpose=purpose,
    ))
    db.flush()


def verify_totp(db: Session, user: User, code: str, *, allow_pending=False):
    factor = db.query(UserTOTP).filter_by(user_id=user.id).with_for_update().first()
    if not factor or (not factor.confirmed_at and not allow_pending):
        raise MFAInvalidError("Authenticator app is not enabled.")
    current_step = int(time.time() // 30)
    secret = decrypt_secret(factor.encrypted_secret)
    accepted_step = next((step for step in (current_step - 1, current_step, current_step + 1)
                          if step > factor.last_accepted_step and hmac.compare_digest(make_totp(secret, step * 30), code)), None)
    if accepted_step is None:
        user.failed_otp_count += 1
        if user.failed_otp_count >= 2:
            user.is_locked = True
            user.active_session_id = "revoked"
            raise AccountLockedError("Too many failed authenticator codes. Contact an administrator.")
        raise MFAInvalidError("Invalid or already used authenticator code.")
    factor.last_accepted_step = accepted_step
    if allow_pending and not factor.confirmed_at:
        from datetime import datetime, timezone
        factor.confirmed_at = datetime.now(timezone.utc)
    user.failed_otp_count = 0
    db.add(factor)
    db.add(user)


def verify_mfa_method(db: Session, user: User, code: str, purpose: str, event_id: str, method: str):
    if method == "totp":
        challenge = db.query(MFAVerification).filter_by(
            user_id=user.id, login_event_id=event_id, purpose=purpose,
            is_used=False, is_expired=False,
        ).order_by(MFAVerification.created_at.desc()).first()
        if not challenge:
            raise MFAInvalidError("An active verification challenge is required.")
        from datetime import datetime, timezone
        expires_at = challenge.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            challenge.is_expired = True
            db.add(challenge)
            raise MFAInvalidError("This authenticator challenge has expired.")
        verify_totp(db, user, code)
        challenge.is_used = True
        db.add(challenge)
    elif method == "sms":
        from app.services.adaptive_auth_service import verify_mfa_challenge
        verify_mfa_challenge(db, user, code, purpose=purpose, login_event_id=event_id)
    else:
        raise MFAInvalidError("Unsupported verification method.")
