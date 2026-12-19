from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    TIMESTAMP,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.schema import Base


class DeviceCommand(Base):
    __tablename__ = "device_commands"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('REMOTE_UNLOCK','ENROLL','DELETE_PRINT','SET_KEYPAD_CODE','EDGE')",
            name="ck_device_commands_kind",
        ),
        CheckConstraint(
            "status IN ('PENDING','ACCEPTED','EXECUTED','FAILED','TIMEOUT','DENIED')",
            name="ck_device_commands_status",
        ),
        Index("ix_device_commands_device_kind_at", "device_id", "kind", "at"),
        Index(
            "uq_enrollment_reserved_slot",
            "device_id",
            "fingerprint_id",
            unique=True,
            postgresql_where=text("enrollment_slot_state IN ('RESERVED','QUARANTINED')"),
        ),
        Index(
            "uq_device_commands_inflight",
            "device_id",
            unique=True,
            postgresql_where=text("status IN ('PENDING','ACCEPTED')"),
        ),
        UniqueConstraint("admin_id", "request_id", name="uq_device_commands_admin_request"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    request_metadata: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    edge_action: Mapped[str | None] = mapped_column(String(20))
    expected_revision: Mapped[int | None] = mapped_column(Integer)
    request_id: Mapped[UUID]
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"))
    admin_id: Mapped[UUID | None] = mapped_column(ForeignKey("admins.id"))
    connection_id: Mapped[UUID | None]
    kind: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(12))
    reason: Mapped[str | None] = mapped_column(String(80))
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("people.id"), index=True)
    fingerprint_id: Mapped[int | None] = mapped_column(Integer)
    at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    enrollment_deadline: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    enrollment_slot_state: Mapped[str | None] = mapped_column(String(12))
    confirm_on_keypad: Mapped[bool] = mapped_column(Boolean, server_default=false())
