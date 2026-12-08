"""Campaign alerts have no user FK: even every targeted address may be unknown."""
from uuid import uuid4
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, String
from app.database.engine import Base


class FailedSignIn(Base):
    __tablename__ = "failed_signins"
    id = Column(Integer, primary_key=True)
    email = Column(String(320), nullable=False, index=True)
    ip = Column(String(64), nullable=False)
    device = Column(String(64), nullable=False)
    reason = Column(String(32), nullable=False)
    simulated = Column(Boolean, nullable=False)
    at = Column(DateTime, nullable=False)
    __table_args__ = (Index("ix_failure_ip_time", "ip", "at"),
                      Index("ix_failure_device_time", "device", "at"))


class CampaignAlert(Base):
    __tablename__ = "campaign_alerts"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    detected = Column(DateTime, nullable=False)
    last_seen = Column(DateTime, nullable=False, index=True)
    simulated = Column(Boolean, nullable=False)


class CampaignSource(Base):
    __tablename__ = "campaign_sources"
    campaign_id = Column(ForeignKey("campaign_alerts.id"), primary_key=True)
    kind = Column(String(8), primary_key=True)
    value = Column(String(64), primary_key=True)
    last_seen = Column(DateTime, nullable=False)
    __table_args__ = (Index("ix_campaign_source_lookup", "kind", "value", "last_seen"),)


class CampaignAttempt(Base):
    __tablename__ = "campaign_attempts"
    campaign_id = Column(ForeignKey("campaign_alerts.id"), primary_key=True)
    failure_id = Column(ForeignKey("failed_signins.id"), primary_key=True)
