"""Users API routes."""
from typing import Optional
import json
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.dependencies import get_db_session, admin_required, analyst_or_admin_required
from app.core.exceptions import MFAInvalidError, MFARequiredError, ResourceNotFoundError, UserAlreadyExistsError
from app.core.security import hash_password
from app.models.user import User
from app.models.login_event import LoginEvent
from app.models.account_security import SensitiveChange
from app.models.alert import SecurityAlert
from app.models.campaign import CampaignAlert, CampaignAttempt, FailedSignIn
from app.models.risk import RiskAssessment
from app.schemas.user import UserCreate, UserUpdate, UserResponse, UserListResponse
from app.schemas.login import LoginEventSchema
from app.services.password_breach_service import require_unbreached_password
from app.services.totp_service import verify_mfa_method
from app.services.audit_service import write_audit_log
from app.services.decision_explanation import explain_decision
from app.core.ip_resolver import resolve_client_ip

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=UserListResponse)
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    role: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db_session),
    _auth=Depends(analyst_or_admin_required),
):
    """List users with pagination."""
    query = db.query(User)
    if role:
        query = query.filter(User.role == role)
    if is_active is not None:
        query = query.filter(User.is_active == is_active)

    total = query.count()
    total_pages = max(1, (total + page_size - 1) // page_size)
    items = query.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    return UserListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("", response_model=UserResponse)
def create_user(
    body: UserCreate,
    db: Session = Depends(get_db_session),
    _auth=Depends(admin_required),
):
    """Create a new user (admin only)."""
    existing = db.query(User).filter(User.email == body.email).first()
    if existing:
        raise UserAlreadyExistsError()

    require_unbreached_password(body.password)

    normalized_phone = None
    if body.phone_number:
        from app.utils.phone_utils import validate_and_normalize_phone
        from fastapi import HTTPException
        try:
            normalized_phone = validate_and_normalize_phone(body.phone_number)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))

        # Check duplicate phone
        existing_phone = db.query(User).filter(User.phone_number == normalized_phone).first()
        if existing_phone:
            raise HTTPException(status_code=409, detail="A user with this mobile number already exists.")

    user = User(
        email=body.email,
        hashed_password=hash_password(body.password),
        full_name=body.full_name,
        role=body.role,
        is_active=body.is_active,
        mfa_enabled=body.mfa_enabled,
        phone_number=normalized_phone,
        phone_verified=body.phone_verified if normalized_phone else False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/{user_id}", response_model=UserResponse)
def get_user(
    user_id: str,
    db: Session = Depends(get_db_session),
    _auth=Depends(analyst_or_admin_required),
):
    """Get user by ID."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise ResourceNotFoundError("User not found")
    return user


@router.patch("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: str,
    body: UserUpdate,
    request: Request,
    db: Session = Depends(get_db_session),
    _auth: dict = Depends(admin_required),
):
    """Update user attributes (admin only)."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise ResourceNotFoundError("User not found")

    password_actor = None
    if body.password is not None:
        if len(body.password) < 8:
            from fastapi import HTTPException
            raise HTTPException(status_code=422, detail="Password must be at least 8 characters long.")
        require_unbreached_password(body.password)
        if not body.mfa_event_id or not body.otp:
            raise MFARequiredError("A fresh SMS or authenticator verification is required to change a password.")
        password_actor = db.get(User, _auth["sub"])
        change = db.get(SensitiveChange, body.mfa_event_id)
        if not change or change.user_id != password_actor.id or change.action != "change_password":
            raise MFAInvalidError("Start a new password-change verification before continuing.")
        verify_mfa_method(
            db, password_actor, body.otp, purpose="sensitive_change",
            event_id=body.mfa_event_id, method=body.method,
        )
        db.delete(change)

    if body.full_name is not None:
        user.full_name = body.full_name
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.is_locked is not None:
        user.is_locked = body.is_locked
        if body.is_locked:
            user.active_session_id = "revoked"
        if not body.is_locked:
            user.failed_otp_count = 0
            user.failed_login_count = 0
            user.locked_until = None
    if body.mfa_enabled is not None:
        user.mfa_enabled = body.mfa_enabled
    if body.password is not None:
        user.hashed_password = hash_password(body.password)
        user.active_session_id = "revoked"
        write_audit_log(
            db, "ADMIN_PASSWORD_CHANGED", user_id=user.id,
            resource_type="user", resource_id=user.id,
            ip_address=resolve_client_ip(request).ip,
            details={"admin_id": password_actor.id},
        )

    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/{user_id}/logins")
def get_user_login_history(
    user_id: str,
    limit: int = 20,
    db: Session = Depends(get_db_session),
    _auth=Depends(analyst_or_admin_required),
):
    """Get recent login history for a specific user."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise ResourceNotFoundError("User not found")

    events = (
        db.query(LoginEvent)
        .filter(LoginEvent.user_id == user_id)
        .order_by(LoginEvent.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": e.id,
            "ip_address": e.ip_address,
            "country": e.country,
            "city": e.city,
            "success": e.success,
            "mfa_required": e.mfa_required,
            "is_new_device": e.is_new_device,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in events
    ]


@router.get("/{user_id}/timeline")
def get_user_incident_timeline(
    user_id: str,
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db_session),
    _auth=Depends(analyst_or_admin_required),
):
    """Combine authentication decisions, campaign failures, and alerts for an identity."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise ResourceNotFoundError("User not found")

    events = []
    login_rows = (
        db.query(LoginEvent, RiskAssessment)
        .outerjoin(RiskAssessment, LoginEvent.id == RiskAssessment.login_event_id)
        .filter(LoginEvent.user_id == user_id)
        .order_by(LoginEvent.created_at.desc())
        .limit(limit)
        .all()
    )
    for login, risk in login_rows:
        reasons = []
        if risk and risk.reasons:
            try:
                reasons = json.loads(risk.reasons)
            except (TypeError, ValueError):
                reasons = []
        decision = risk.decision if risk else ("mfa" if login.mfa_required else "allow" if login.success else "block")
        events.append({
            "id": login.id,
            "type": "login",
            "timestamp": login.created_at.isoformat() if login.created_at else None,
            "decision": decision,
            "success": bool(login.success),
            "ip_address": login.ip_address,
            "country": login.country,
            "city": login.city,
            "risk_score": risk.risk_score if risk else None,
            "risk_level": risk.risk_level if risk else None,
            "explanation": explain_decision(decision, reasons, login.failure_reason),
        })

    failure_rows = (
        db.query(FailedSignIn)
        .filter(FailedSignIn.email == user.email)
        .order_by(FailedSignIn.at.desc(), FailedSignIn.id.desc())
        .limit(limit)
        .all()
    )
    failure_ids = [failure.id for failure in failure_rows]
    campaigns_by_failure = {}
    if failure_ids:
        campaign_rows = (
            db.query(CampaignAttempt.failure_id, CampaignAlert.id)
            .join(CampaignAlert, CampaignAlert.id == CampaignAttempt.campaign_id)
            .filter(CampaignAttempt.failure_id.in_(failure_ids))
            .all()
        )
        campaigns_by_failure = {failure_id: campaign_id for failure_id, campaign_id in campaign_rows}
    for failure in failure_rows:
        campaign_id = campaigns_by_failure.get(failure.id)
        events.append({
            "id": f"failure-{failure.id}",
            "type": "campaign_failure" if campaign_id else "failed_login",
            "timestamp": failure.at.isoformat() if failure.at else None,
            "decision": "block",
            "success": False,
            "ip_address": failure.ip,
            "campaign_id": campaign_id,
            "explanation": "A password check failed. No password was recorded." if failure.reason == "invalid_password"
                else "A sign-in attempt failed. No password was recorded.",
        })

    alerts = (
        db.query(SecurityAlert)
        .filter(SecurityAlert.user_id == user_id)
        .order_by(SecurityAlert.created_at.desc())
        .limit(limit)
        .all()
    )
    for alert in alerts:
        events.append({
            "id": f"alert-{alert.id}",
            "type": "security_alert",
            "timestamp": alert.created_at.isoformat() if alert.created_at else None,
            "decision": None,
            "severity": alert.severity,
            "status": alert.status,
            "title": alert.title,
            "login_event_id": alert.login_event_id,
            "explanation": alert.description or alert.title,
        })

    events.sort(key=lambda item: item["timestamp"] or "", reverse=True)
    return {"user_id": user.id, "email": user.email, "events": events[:limit], "total": len(events)}
