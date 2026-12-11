"""Zero Trust Access Logs, Security Alerts, and Authentication Events models."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AccessRequestLog(Base):
    __tablename__ = "access_request_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    request_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    username: Mapped[str] = mapped_column(String(64), index=True)
    user_role: Mapped[str] = mapped_column(String(64), default="")
    user_department: Mapped[str] = mapped_column(String(100), default="")
    device_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("registered_devices.id", ondelete="SET NULL"), nullable=True, index=True)
    device_name: Mapped[str] = mapped_column(String(120), default="Unregistered")
    device_trust_status: Mapped[str] = mapped_column(String(32), default="unregistered")
    resource: Mapped[str] = mapped_column(String(100), index=True)
    action: Mapped[str] = mapped_column(String(40), default="access")
    source_vlan: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_ip: Mapped[str] = mapped_column(String(64), default="127.0.0.1")
    mfa_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    policy_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("access_policies.id", ondelete="SET NULL"), nullable=True)
    policy_name: Mapped[str] = mapped_column(String(120), default="Default-Deny")
    decision: Mapped[str] = mapped_column(String(32), index=True)  # ALLOW, DENY, REQUIRE_MFA, REQUIRE_ADMIN_APPROVAL
    reason: Mapped[str] = mapped_column(Text, default="")
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, index=True)


class SecurityAlert(Base):
    __tablename__ = "security_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    alert_type: Mapped[str] = mapped_column(String(64), index=True)
    severity: Mapped[str] = mapped_column(String(16), default="medium", index=True)  # low, medium, high, critical
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    username: Mapped[str] = mapped_column(String(64), default="", index=True)
    device_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("registered_devices.id", ondelete="SET NULL"), nullable=True)
    resource: Mapped[str] = mapped_column(String(100), default="")
    status: Mapped[str] = mapped_column(String(24), default="open", index=True)  # open, acknowledged, resolved
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    acknowledged_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, index=True)


class AuthenticationEvent(Base):
    __tablename__ = "authentication_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(64), index=True)
    auth_method: Mapped[str] = mapped_column(String(32), index=True)  # ad_bind, console_login, totp_mfa, device_token
    outcome: Mapped[str] = mapped_column(String(16), index=True)  # success, failure
    failure_reason: Mapped[str] = mapped_column(Text, default="")
    source_ip: Mapped[str] = mapped_column(String(64), default="127.0.0.1")
    device_uid: Mapped[str] = mapped_column(String(64), default="")
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, index=True)
