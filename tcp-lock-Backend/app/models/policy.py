from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import TIMESTAMP, Boolean, CheckConstraint, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.schema import Base


class DoorSecurity(Base):
    __tablename__ = "door_security"
    __table_args__ = (
        CheckConstraint("mode IN ('NORMAL','ELEVATED','LOCKDOWN')", name="ck_door_security_mode"),
    )

    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"), primary_key=True)
    mode: Mapped[str] = mapped_column(String(9), server_default="NORMAL")
    dual_required: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    door_open_alarm_seconds: Mapped[int] = mapped_column(Integer, server_default="300")
    failed_scan_lockout_threshold: Mapped[int | None] = mapped_column(
        Integer().evaluates_none(), server_default="5"
    )
    failed_scan_cooldown_seconds: Mapped[int] = mapped_column(Integer, server_default="15")
    relock_if_not_open_seconds: Mapped[int] = mapped_column(Integer, server_default="5")
    dual_approval_window_seconds: Mapped[int] = mapped_column(Integer, server_default="30")
    config_revision: Mapped[int] = mapped_column(Integer, server_default="1")
    cooldown_until: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    failures_reset_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))


class TemporaryAccess(Base):
    __tablename__ = "temporary_access"
    __table_args__ = (
        CheckConstraint("start_at < end_at", name="ck_temporary_access_window"),
        Index("ix_temporary_access_door_user", "door_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), index=True)
    start_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    end_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))


class DualSession(Base):
    __tablename__ = "dual_sessions"

    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"), primary_key=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"), index=True)
    first_user_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), index=True)
    first_slot: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), index=True)


class DoorSignal(Base):
    __tablename__ = "door_signals"
    __table_args__ = (
        CheckConstraint("position IN ('OPEN','CLOSED')", name="ck_door_signals_position"),
        Index("ix_door_signals_device_at", "device_id", "at"),
    )

    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"))
    position: Mapped[str] = mapped_column(String(6))
    at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))


class SecurityAlert(Base):
    __tablename__ = "security_alerts"
    __table_args__ = (
        Index("ix_security_alerts_door_at", "door_id", "at"),
        Index(
            "uq_security_alert_open",
            "door_id",
            "kind",
            unique=True,
            postgresql_where=text("resolved_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"))
    kind: Mapped[str] = mapped_column(String(40))
    at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    evidence: Mapped[list[dict]] = mapped_column(JSONB)


class RiskEvent(Base):
    __tablename__ = "risk_events"
    __table_args__ = (
        CheckConstraint("level IN ('LOW','MEDIUM','HIGH') AND score > 0", name="ck_risk_events_score"),
        Index("ix_risk_events_door_at", "door_id", "at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"))
    at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    score: Mapped[int] = mapped_column(Integer)
    level: Mapped[str] = mapped_column(String(6))
    evidence: Mapped[list[dict]] = mapped_column(JSONB)
