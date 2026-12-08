"""Authentication API routes."""
from datetime import datetime, timedelta, timezone
import uuid
from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.dependencies import get_db_session
from app.core.exceptions import (
    ResourceNotFoundError,
    MFAInvalidError,
    AccountLockedError,
    UserAlreadyExistsError,
)
from slowapi.errors import RateLimitExceeded
from app.services.campaign_service import notify_campaigns, record_failure
from app.services.telemetry_service import parse_telemetry
from app.core.rate_limit import limiter
from app.core.security import start_session, decode_token, get_current_user, hash_password
from app.models.login_event import LoginEvent
from app.models.account_security import LoginReview, PendingSessionMFA, SensitiveChange, UserTOTP
from app.services.totp_service import (
    encrypt_secret, new_secret, provisioning_uri, start_totp_login_challenge,
    verify_mfa_method, verify_totp,
)
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.models.user import User, UserTimeZone
from app.utils.phone_utils import validate_and_normalize_phone, mask_phone_number
from app.schemas.auth import (
    AccountMFAChallengeRequest, AccountMFAConfirmRequest, PhoneChangeOTPRequest, WasThisYouRequest,
    LoginRequest,
    LoginResponse,
    MFAVerifyRequest,
    MFAVerifyResponse,
    MFAResendRequest,
    RegisterRequest,
    RegisterResponse,
    VerifyRegistrationOTPRequest,
    VerifyRegistrationOTPResponse,
)
from app.services.adaptive_auth_service import create_mfa_challenge, verify_mfa_challenge
from app.services.auth_service import process_login
from app.services.audit_service import write_audit_log
from app.core.ip_resolver import resolve_client_ip
from app.services.session_security_service import session_context_change_reason
from app.services.password_breach_service import require_unbreached_password
from app.services.geo_service import get_geo

router = APIRouter(prefix="/auth", tags=["auth"])


def _get_client_ip(request: Request) -> str:
    """Get the client's real IP address from headers or connection using topology-aware resolver."""
    info = resolve_client_ip(request)
    return info.ip


@router.post("/register", response_model=RegisterResponse)
@limiter.limit(settings.RATE_LIMIT_LOGIN)
def register(
    request: Request,
    body: RegisterRequest,
    db: Session = Depends(get_db_session),
):
    """
    User self-registration with mandatory mobile phone verification.
    Validates mobile format (supports Indian & international E.164), checks for duplicates,
    and dispatches a 6-digit registration OTP via SMS.
    """
    from fastapi import HTTPException

    # 1. Check duplicate email
    existing = db.query(User).filter(User.email == body.email).first()
    if existing:
        raise UserAlreadyExistsError()

    require_unbreached_password(body.password)

    # 2. Validate and normalize mobile number
    try:
        normalized_phone = validate_and_normalize_phone(body.phone_number)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    # 3. Check duplicate phone number
    existing_phone = db.query(User).filter(User.phone_number == normalized_phone).first()
    if existing_phone:
        raise HTTPException(status_code=409, detail="A user with this mobile number already exists.")

    # 4. Create user record (phone_verified=False initially)
    user = User(
        email=body.email,
        hashed_password=hash_password(body.password),
        full_name=body.full_name or body.email.split("@")[0],
        role="user",
        is_active=True,
        phone_number=normalized_phone,
        phone_verified=False,
        mfa_enabled=True,
    )
    db.add(user)
    db.flush()

    # 5. Dispatch Registration OTP via SMS
    mfa_res = create_mfa_challenge(
        db,
        user,
        purpose="registration_verify",
        target_phone=normalized_phone,
    )

    write_audit_log(
        db,
        "USER_REGISTRATION_INITIATED",
        user_id=user.id,
        ip_address=_get_client_ip(request),
        status="pending_verification",
        details={"phone_masked": mfa_res.masked_phone},
    )

    db.commit()

    return RegisterResponse(
        user_id=user.id,
        email=user.email,
        phone_number_masked=mfa_res.masked_phone,
        phone_verified=False,
        message="Account created. Please enter the 6-digit code sent via SMS to verify your mobile number.",
        delivery_status=mfa_res.delivery_status,
        dev_otp=mfa_res.plain_otp if mfa_res.provider == "mock" and settings.APP_ENV != "production" else None,
    )


@router.post("/verify-registration-otp", response_model=VerifyRegistrationOTPResponse)
@router.post("/register/verify", response_model=VerifyRegistrationOTPResponse)
@limiter.limit(settings.RATE_LIMIT_OTP)
def verify_registration_otp(
    request: Request,
    response: Response,
    body: VerifyRegistrationOTPRequest,
    db: Session = Depends(get_db_session),
):
    """
    Verify registration OTP sent to mobile phone.
    Once verified, marks phone_verified=True and issues authentication token.
    """
    user = None
    if body.user_id:
        user = db.query(User).filter(User.id == body.user_id).first()
    if not user and body.email:
        user = db.query(User).filter(User.email == body.email).first()

    if not user:
        raise ResourceNotFoundError("User not found for registration verification")

    # Verify registration OTP
    try:
        verify_mfa_challenge(db, user, body.otp, purpose="registration_verify")
    except (MFAInvalidError, AccountLockedError) as err:
        write_audit_log(
            db,
            "REGISTRATION_OTP_FAILED",
            user_id=user.id,
            ip_address=_get_client_ip(request),
            status="failure",
            details={"error": str(err)},
        )
        db.commit()
        raise

    write_audit_log(
        db,
        "PHONE_VERIFIED",
        user_id=user.id,
        ip_address=_get_client_ip(request),
        status="success",
        details={"phone_masked": mask_phone_number(user.phone_number)},
    )
    token = start_session(user)
    db.commit()
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=settings.APP_ENV == "production",
        samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )

    return VerifyRegistrationOTPResponse(
        user_id=user.id,
        email=user.email,
        phone_verified=True,
        message="Mobile number verified successfully. Welcome to the platform!",
        access_token=token,
        token_type="bearer",
    )


@router.post("/login", response_model=LoginResponse)
def login(
    request: Request,
    response: Response,
    body: LoginRequest,
    db: Session = Depends(get_db_session),
):
    try:
        return _limited_login(request=request, response=response, body=body, db=db)
    except RateLimitExceeded:
        telemetry = parse_telemetry(request.headers.get("User-Agent"), body.device_fingerprint)
        updates = record_failure(db, body.email, _get_client_ip(request), telemetry.fingerprint_hash,
                                 "rate_limited", device_present=bool(body.device_fingerprint))
        db.commit()
        notify_campaigns(updates)
        raise


@limiter.limit(settings.RATE_LIMIT_LOGIN)
def _limited_login(request: Request, response: Response, body: LoginRequest, db: Session):
    """Authenticate user with adaptive risk-based authentication."""
    client_ip_info = resolve_client_ip(request, client_reported_ip=body.client_reported_ip)
    ua = request.headers.get("User-Agent", "Unknown")

    result = process_login(
        db,
        body.email,
        body.password,
        client_ip_info.ip,
        ua,
        device_fingerprint=body.device_fingerprint,
        device_category=body.device_category,
        campaign_ip=_get_client_ip(request),
        ip_source=client_ip_info.source,
        ip_trust_status=client_ip_info.trust_status,
    )

    user = db.query(User).filter(User.id == result["user_id"]).first()
    if user:
        result["user"] = {
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "full_name": user.full_name,
        }

    # If MFA is required, dispatch SMS OTP challenge to the user's verified phone
    if result.get("mfa_required"):
        factor = db.get(UserTOTP, user.id) if user else None
        result["totp_available"] = bool(factor and factor.confirmed_at)
        if user:
            try:
                mfa_res = create_mfa_challenge(
                    db,
                    user,
                    login_event_id=result.get("login_event_id"),
                    purpose="login_mfa",
                )
                db.commit()
                result["destination_masked"] = mfa_res.masked_phone
                result["delivery_status"] = mfa_res.delivery_status
                result["delivery_channel"] = "sms"
                if mfa_res.provider == "mock" and settings.APP_ENV != "production":
                    result["dev_otp"] = mfa_res.plain_otp
            except MFAInvalidError as e:
                if result["totp_available"]:
                    start_totp_login_challenge(db, user, result.get("login_event_id"))
                    db.commit()
                    result["delivery_channel"] = "totp"
                    result["destination_masked"] = "Authenticator app"
                    result["delivery_status"] = "available"
                else:
                    result["message"] = str(e)

    # Set auth cookie if access_token issued
    if result.get("access_token"):
        response.set_cookie(
            key="access_token",
            value=result["access_token"],
            httponly=True,
            secure=settings.APP_ENV == "production",
            samesite="lax",
            max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    return result


@router.post("/mfa/verify", response_model=MFAVerifyResponse)
@router.post("/verify-otp", response_model=MFAVerifyResponse)
@limiter.limit(settings.RATE_LIMIT_OTP)
def verify_mfa(
    request: Request,
    response: Response,
    body: MFAVerifyRequest,
    db: Session = Depends(get_db_session),
):
    """Verify MFA OTP and complete login."""
    login_event = db.get(LoginEvent, body.login_event_id) if body.login_event_id else None
    if not login_event or not login_event.mfa_required or login_event.mfa_completed:
        raise MFAInvalidError("An active login challenge is required")
    user = db.get(User, login_event.user_id)
    if not user or not user.is_active or user.is_locked:
        raise MFAInvalidError("Account unavailable")

    # Verify OTP against stored hash
    try:
        verify_mfa_method(db, user, body.otp, purpose="login_mfa",
                          event_id=login_event.id, method=body.method)
    except (MFAInvalidError, AccountLockedError) as err:
        write_audit_log(
            db,
            "MFA_FAILED",
            user_id=user.id,
            ip_address=_get_client_ip(request),
            status="failure",
            details={"error": str(err)},
        )
        updates = record_failure(db, user.email, _get_client_ip(request),
                                 login_event.fingerprint_hash or parse_telemetry(request.headers.get("User-Agent")).fingerprint_hash,
                                 "mfa_failed", device_present=False)
        db.commit()
        notify_campaigns(updates)
        raise

    # Mark login event as completed
    if login_event:
        login_event.mfa_completed = True
        user.last_login_at = datetime.now(timezone.utc)
        login_event.success = True
        login_event.failure_reason = None
        db.add(login_event)

    if db.get(PendingSessionMFA, user.id):
        db.delete(db.get(PendingSessionMFA, user.id))
    risk_record = login_event.risk_assessment
    login_confirmation_required = bool(risk_record and risk_record.decision == "mfa")
    if login_confirmation_required:
        db.merge(LoginReview(login_event_id=login_event.id, user_id=user.id, status="pending"))

    write_audit_log(
        db,
        "MFA_SUCCESS",
        user_id=user.id,
        ip_address=_get_client_ip(request),
        status="success",
        details={"destination_masked": mask_phone_number(user.phone_number)},
    )
    token = start_session(user, login_event.id)
    db.commit()
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=settings.APP_ENV == "production",
        samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )

    return MFAVerifyResponse(
        access_token=token,
        token_type="bearer",
        email=user.email,
        role=user.role,
        user={
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "full_name": user.full_name,
        },
        login_confirmation_required=login_confirmation_required,
    )


@router.post("/mfa/resend")
@router.post("/resend-otp")
@limiter.limit(settings.RATE_LIMIT_OTP)
def resend_mfa(
    request: Request,
    body: MFAResendRequest,
    db: Session = Depends(get_db_session),
):
    """Resend a new MFA OTP via SMS for an active login or registration challenge."""
    login_event = None
    user = None

    if body.login_event_id:
        login_event = db.query(LoginEvent).filter(LoginEvent.id == body.login_event_id).first()
        if login_event:
            user = db.query(User).filter(User.id == login_event.user_id).first()

    if not user and body.email:
        user = db.query(User).filter(User.email == body.email).first()

    if not user:
        raise ResourceNotFoundError("User not found")

    login_evt_id = login_event.id if login_event else None
    purpose = getattr(body, "purpose", "login_mfa") or "login_mfa"

    if purpose == "login_mfa" and (not login_event or not login_event.mfa_required or login_event.mfa_completed):
        raise MFAInvalidError("An active login challenge is required")
    if purpose not in {"login_mfa", "registration_verify"} or (purpose == "registration_verify" and user.phone_verified):
        raise MFAInvalidError("Invalid challenge purpose")
    mfa_res = create_mfa_challenge(db, user, login_event_id=login_evt_id, purpose=purpose)
    db.commit()

    return {
        "message": f"OTP resent successfully via SMS to {mfa_res.masked_phone}.",
        "destination_masked": mfa_res.masked_phone,
        "delivery_status": mfa_res.delivery_status,
        "dev_otp": mfa_res.plain_otp if mfa_res.provider == "mock" and settings.APP_ENV != "production" else None,
    }


@router.put("/me/time-zone")
def enroll_time_zone(name: str = Body(embed=True, min_length=1, max_length=128),
                     payload: dict = Depends(get_current_user), db: Session = Depends(get_db_session)):
    """Enroll once from an authenticated browser. Subsequent sign-ins cannot move the baseline."""
    try:
        ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError):
        raise HTTPException(status_code=422, detail="Unknown IANA time zone")
    user_id = payload["sub"]
    profile = db.get(UserTimeZone, user_id)
    if profile is None:
        profile = UserTimeZone(user_id=user_id, name=name)
        db.add(profile)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            profile = db.get(UserTimeZone, user_id)
            if profile is None:
                raise
    return {"name": profile.name}


@router.get("/me")
def get_me(
    request: Request,
    payload: dict = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    """Return profile and re-check a bound session's device and country."""
    user = db.query(User).filter(User.id == payload.get("sub")).first()
    if not user:
        raise ResourceNotFoundError("User not found")

    event_id = payload.get("sid")
    event = db.get(LoginEvent, event_id) if event_id else None
    if event and event.user_id == user.id and event.success and not event.is_simulated:
        user_agent = request.headers.get("User-Agent", "Unknown")
        fingerprint = request.headers.get("X-Device-Fingerprint")
        category = request.headers.get("X-Device-Category")
        reason = session_context_change_reason(event, user_agent, fingerprint, category, None)
        if not reason and event.country:
            current_ip = resolve_client_ip(
                request, client_reported_ip=request.headers.get("X-Client-Reported-IP")
            )
            if current_ip.ip != event.ip_address:
                current_geo = get_geo(current_ip.ip)
                reason = session_context_change_reason(
                    event, user_agent, fingerprint, category, current_geo.get("country")
                )
        if reason:
            db.merge(PendingSessionMFA(user_id=user.id, reason=reason))
            user.active_session_id = "revoked"
            write_audit_log(
                db, "SESSION_CONTEXT_CHANGED", user_id=user.id,
                ip_address=resolve_client_ip(request).ip, status="step_up_required",
                details={"reason": reason},
            )
            db.commit()
            from app.core.exceptions import TokenInvalidError
            raise TokenInvalidError("Your sign-in device or location changed. Sign in again to verify.")

    review = db.get(LoginReview, event_id) if event_id else None
    review_details = None
    if review and review.status == "pending" and event:
        review_details = {
            "event_id": event.id, "ip_address": event.ip_address,
            "country": event.country, "city": event.city,
            "created_at": event.created_at.isoformat() if event.created_at else None,
        }
    factor = db.get(UserTOTP, user.id)
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
        "phone_number": user.phone_number,
        "phone_number_masked": mask_phone_number(user.phone_number),
        "phone_verified": user.phone_verified,
        "totp_enabled": bool(factor and factor.confirmed_at),
        "login_review": review_details,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.post("/me/login-review")
def respond_to_login_review(
    body: WasThisYouRequest,
    payload: dict = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    if body.event_id != payload.get("sid"):
        raise ResourceNotFoundError("Login review not found")
    review = db.get(LoginReview, body.event_id)
    event = db.get(LoginEvent, body.event_id)
    user = db.get(User, payload["sub"])
    if not review or review.user_id != user.id or not event or review.status != "pending":
        raise ResourceNotFoundError("Login review not found")
    review.status = "confirmed" if body.was_you else "denied"
    review.responded_at = datetime.now(timezone.utc)
    if not body.was_you:
        user.active_session_id = "revoked"
        event.success = False
        event.failure_reason = "USER_REPORTED_UNRECOGNIZED"
    write_audit_log(
        db, "LOGIN_REVIEW_RESPONDED", user_id=user.id, ip_address=event.ip_address,
        status="confirmed" if body.was_you else "session_ended",
        details={"login_event_id": event.id, "was_you": body.was_you},
    )
    db.commit()
    return {"session_ended": not body.was_you}


@router.post("/account/mfa-challenge")
@limiter.limit(settings.RATE_LIMIT_OTP)
def account_mfa_challenge(
    body: AccountMFAChallengeRequest,
    request: Request,
    payload: dict = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    user = db.get(User, payload["sub"])
    factor = db.get(UserTOTP, user.id)
    new_phone = None
    if body.action == "change_phone":
        if not body.new_phone:
            raise HTTPException(status_code=422, detail="A new mobile number is required.")
        try:
            new_phone = validate_and_normalize_phone(body.new_phone)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if db.query(User).filter(User.phone_number == new_phone, User.id != user.id).first():
            raise HTTPException(status_code=409, detail="That mobile number is already in use.")
    if not user.phone_verified and not (factor and factor.confirmed_at):
        raise MFAInvalidError("Set up a verified MFA method before changing account security details.")
    if body.action in {"enable_totp", "disable_totp"} and not user.phone_verified:
        raise MFAInvalidError("A verified mobile number is needed to change authenticator settings.")
    if body.action == "enable_totp" and factor and factor.confirmed_at:
        raise HTTPException(status_code=409, detail="An authenticator app is already enabled.")
    if body.action == "disable_totp" and not (factor and factor.confirmed_at):
        raise HTTPException(status_code=409, detail="An authenticator app is not enabled.")

    now = datetime.now(timezone.utc)
    event = LoginEvent(
        id=str(uuid.uuid4()), user_id=user.id, ip_address=resolve_client_ip(request).ip,
        user_agent=request.headers.get("User-Agent"), success=False,
        failure_reason="ACCOUNT_CHANGE_PENDING", mfa_required=True,
        mfa_completed=False, created_at=now,
    )
    db.add(event)
    db.flush()
    change = SensitiveChange(
        login_event_id=event.id, user_id=user.id, action=body.action, new_phone=new_phone,
        expires_at=now + timedelta(minutes=settings.MFA_OTP_EXPIRE_MINUTES),
    )
    db.add(change)
    require_sms = body.action in {"enable_totp", "disable_totp"} or not (factor and factor.confirmed_at)
    if require_sms or user.phone_verified:
        try:
            challenge = create_mfa_challenge(db, user, login_event_id=event.id, purpose="sensitive_change")
            db.commit()
            return {
                "login_event_id": event.id, "delivery_channel": "sms",
                "destination_masked": challenge.masked_phone,
                "delivery_status": challenge.delivery_status,
                "dev_otp": challenge.plain_otp if challenge.provider == "mock" and settings.APP_ENV != "production" else None,
                "totp_available": bool(factor and factor.confirmed_at and body.action not in {"enable_totp", "disable_totp"}),
            }
        except MFAInvalidError:
            if not factor or not factor.confirmed_at or require_sms:
                raise
    start_totp_login_challenge(db, user, event.id, purpose="sensitive_change")
    db.commit()
    return {
        "login_event_id": event.id, "delivery_channel": "totp",
        "destination_masked": "Authenticator app", "delivery_status": "available",
        "totp_available": True,
    }


@router.post("/account/confirm-change")
@limiter.limit(settings.RATE_LIMIT_OTP)
def confirm_account_change(
    request: Request,
    body: AccountMFAConfirmRequest,
    payload: dict = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    user = db.get(User, payload["sub"])
    change = db.get(SensitiveChange, body.login_event_id)
    if not change or change.user_id != user.id or change.action not in {"change_password", "change_phone", "enable_totp", "disable_totp"}:
        raise ResourceNotFoundError("Account change challenge not found")
    expires_at = change.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        db.delete(change)
        db.commit()
        raise MFAInvalidError("Verification expired. Start the account change again.")
    if change.action == "change_password":
        if not body.new_password or len(body.new_password) < 8:
            raise HTTPException(status_code=422, detail="Password must be at least 8 characters long.")
        require_unbreached_password(body.new_password)
    if change.action == "change_phone" and not change.phone_verified_at:
        if not change.new_phone:
            raise HTTPException(status_code=422, detail="The requested phone number is missing.")
    if change.action in {"enable_totp", "disable_totp"} and body.method != "sms":
        raise MFAInvalidError("Authenticator settings must be confirmed using your current SMS method.")

    verify_mfa_method(db, user, body.otp, purpose="sensitive_change",
                      event_id=body.login_event_id, method=body.method)
    if change.action == "disable_totp":
        factor = db.get(UserTOTP, user.id)
        if not factor or not factor.confirmed_at:
            raise ResourceNotFoundError("Authenticator app is not enabled.")
        db.delete(factor)
        db.delete(change)
        write_audit_log(db, "TOTP_DISABLED", user_id=user.id, status="success")
        db.commit()
        return {"message": "Authenticator app disabled."}
    if change.action == "change_password":
        user.hashed_password = hash_password(body.new_password)
        db.delete(change)
        write_audit_log(db, "PASSWORD_CHANGED", user_id=user.id, status="success")
        db.commit()
        return {"message": "Password updated. Your next sign-in will use the new password."}
    if change.action == "change_phone":
        if change.phone_verified_at:
            raise MFAInvalidError("A verification code has already been sent to the new mobile number.")
        challenge = create_mfa_challenge(
            db, user, login_event_id=body.login_event_id,
            purpose="phone_change_verify", target_phone=change.new_phone,
        )
        change.phone_verified_at = datetime.now(timezone.utc)
        db.add(change)
        db.commit()
        return {
            "message": "Enter the code sent to the new mobile number.",
            "destination_masked": challenge.masked_phone,
            "delivery_status": challenge.delivery_status,
            "dev_otp": challenge.plain_otp if challenge.provider == "mock" and settings.APP_ENV != "production" else None,
            "phone_verification_required": True,
        }
    secret = new_secret()
    db.merge(UserTOTP(user_id=user.id, encrypted_secret=encrypt_secret(secret), confirmed_at=None, last_accepted_step=-1))
    db.delete(change)
    db.commit()
    return {"secret": secret, "provisioning_uri": provisioning_uri(secret, user.email)}


@router.post("/account/verify-new-phone")
@limiter.limit(settings.RATE_LIMIT_OTP)
def verify_new_phone(
    request: Request,
    body: PhoneChangeOTPRequest,
    payload: dict = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    user = db.get(User, payload["sub"])
    change = db.get(SensitiveChange, body.login_event_id)
    if not change or change.user_id != user.id or change.action != "change_phone" or not change.phone_verified_at:
        raise ResourceNotFoundError("Phone change challenge not found")
    verify_mfa_challenge(db, user, body.otp, purpose="phone_change_verify", login_event_id=body.login_event_id)
    user.phone_number = change.new_phone
    user.phone_verified = True
    db.delete(change)
    write_audit_log(db, "PHONE_NUMBER_CHANGED", user_id=user.id, status="success")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="That mobile number is already in use.") from exc
    return {"message": "Mobile number updated and verified.", "phone_number_masked": mask_phone_number(user.phone_number)}


@router.post("/totp/confirm")
@limiter.limit(settings.RATE_LIMIT_OTP)
def confirm_totp(
    request: Request,
    otp: str = Body(embed=True),
    payload: dict = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    user = db.get(User, payload["sub"])
    factor = db.get(UserTOTP, user.id)
    if not factor or factor.confirmed_at:
        raise MFAInvalidError("No pending authenticator enrollment was found.")
    verify_totp(db, user, otp, allow_pending=True)
    db.commit()
    return {"enabled": True}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db_session)):
    """Log out current user by clearing the auth cookie."""
    header = request.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else request.cookies.get("access_token")
    if token:
        from app.core.exceptions import TokenInvalidError, TokenExpiredError
        try:
            payload = decode_token(token)
            db.query(User).filter(User.id == payload.get("sub"), User.active_session_id == payload.get("sid")).update(
                {"active_session_id": "revoked"})
            db.commit()
        except (TokenInvalidError, TokenExpiredError):
            pass
    response.delete_cookie("access_token")
    return {"message": "Logged out successfully"}
