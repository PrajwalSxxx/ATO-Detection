from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from app.database.engine import Base


class UserTOTP(Base):
    __tablename__ = "user_totp"
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    encrypted_secret = Column(Text, nullable=False)
    confirmed_at = Column(DateTime(timezone=True))
    last_accepted_step = Column(Integer, nullable=False, default=-1)


class PendingSessionMFA(Base):
    __tablename__ = "pending_session_mfa"
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    reason = Column(String(32), nullable=False)
    detected_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class LoginReview(Base):
    __tablename__ = "login_reviews"
    login_event_id = Column(ForeignKey("login_events.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(16), nullable=False, default="pending")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    responded_at = Column(DateTime(timezone=True))


class SensitiveChange(Base):
    __tablename__ = "sensitive_changes"
    login_event_id = Column(ForeignKey("login_events.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    action = Column(String(20), nullable=False)
    new_phone = Column(String(30))
    expires_at = Column(DateTime(timezone=True), nullable=False)
    phone_verified_at = Column(DateTime(timezone=True))
