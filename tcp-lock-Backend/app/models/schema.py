from datetime import datetime, time
from uuid import UUID, uuid4

from sqlalchemy import (
    TIMESTAMP,
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Admin(Base):
    __tablename__ = "admins"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    failed_attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    locked_until: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))


class AdminSession(Base):
    __tablename__ = "admin_sessions"

    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    admin_id: Mapped[UUID] = mapped_column(ForeignKey("admins.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), index=True)


class Person(Base):
    __tablename__ = "people"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class Door(Base):
    __tablename__ = "doors"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    location: Mapped[str] = mapped_column(String(100))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint("position IN ('OPEN', 'CLOSED')", name="ck_devices_position"),
        CheckConstraint("actuator IN ('LOCKED', 'UNLOCKED')", name="ck_devices_actuator"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    position: Mapped[str | None] = mapped_column(String(8))
    actuator: Mapped[str | None] = mapped_column(String(8))
    last_seen: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    connection_id: Mapped[UUID | None]
    heartbeat_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    actuator_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    firmware: Mapped[str | None] = mapped_column(String(64))
    sensor_ok: Mapped[bool | None]
    actuator_ok: Mapped[bool | None]
    online: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    policy_version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    applied_policy_version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    sensor_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    opened_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))


class Fingerprint(Base):
    __tablename__ = "fingerprints"
    __table_args__ = (CheckConstraint("slot > 0", name="ck_fingerprints_slot"),)

    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"), primary_key=True)
    slot: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), index=True)


class PinCredential(Base):
    __tablename__ = "pin_credentials"
    __table_args__ = (UniqueConstraint("door_id", "pin_digest", name="uq_pin_credentials_door_digest"),)

    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), primary_key=True, index=True)
    pin_digest: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())


class RetiredFingerprint(Base):
    __tablename__ = "retired_fingerprints"
    __table_args__ = (Index("ix_retired_fingerprints_device_slot", "device_id", "slot"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"))
    slot: Mapped[int] = mapped_column(Integer)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"))
    retired_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    policy_version: Mapped[int] = mapped_column(Integer)


class Permission(Base):
    __tablename__ = "permissions"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), primary_key=True)
    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"), primary_key=True, index=True)
    allow: Mapped[bool] = mapped_column(Boolean)


class Schedule(Base):
    __tablename__ = "schedules"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "door_id"],
            ["permissions.user_id", "permissions.door_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("start_time < end_time", name="ck_schedules_time"),
        CheckConstraint(
            "cardinality(days) BETWEEN 1 AND 7 AND days <@ ARRAY[0,1,2,3,4,5,6]::smallint[]",
            name="ck_schedules_days",
        ),
        Index("ix_schedules_permission", "user_id", "door_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID]
    door_id: Mapped[str] = mapped_column(String(64))
    days: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)


class AccessLog(Base):
    __tablename__ = "access_logs"
    __table_args__ = (
        CheckConstraint("result IN ('GRANTED','DENIED','PENDING','ERROR')", name="ck_access_logs_result"),
        CheckConstraint("auth_method IN ('FINGERPRINT','PIN')", name="ck_access_logs_auth_method"),
        Index("ix_access_logs_at", "at", "event_id"),
        Index("ix_access_logs_door_at", "door_id", "at"),
        Index("ix_access_logs_user_at", "user_id", "at"),
    )

    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("people.id"))
    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"))
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"), index=True)
    fingerprint_id: Mapped[int | None]
    auth_method: Mapped[str] = mapped_column(String(16), server_default="FINGERPRINT")
    actor: Mapped[str] = mapped_column(String(205))
    approver_1_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("people.id", name="fk_access_logs_approver_1"), index=True
    )
    approver_2_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("people.id", name="fk_access_logs_approver_2"), index=True
    )
    decision_expires_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    source: Mapped[str] = mapped_column(String(7), server_default="ONLINE")
    policy_version: Mapped[int | None] = mapped_column(Integer)
    at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    result: Mapped[str] = mapped_column(String(8))
    reason: Mapped[str] = mapped_column(String(80))
    received_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_at", "at", "id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    admin_id: Mapped[UUID | None] = mapped_column(ForeignKey("admins.id"), index=True)
    action: Mapped[str] = mapped_column(String(64))
    target: Mapped[str] = mapped_column(String(128))
    at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.clock_timestamp())
