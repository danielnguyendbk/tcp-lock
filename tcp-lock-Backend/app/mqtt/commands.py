from datetime import datetime, timedelta
from os import environ
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import and_, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.mqtt import DeviceCommand
from app.models.schema import AuditLog, Device, Fingerprint, Person
from app.mqtt.wire import MAX_SLOT, WireMessage, stale_after
from app.services.policy import PolicyService

INFLIGHT = ("PENDING", "ACCEPTED")
COMMAND_TTL = timedelta(seconds=5)


class EnrollmentResult(BaseModel):
    original_connection_id: UUID
    user_id: UUID
    fingerprint_id: int = Field(ge=1, le=MAX_SLOT, strict=True)
    accepted_at: AwareDatetime
    stored_at: AwareDatetime | None = None
    slot_state: Literal["UNCHANGED", "OCCUPIED", "UNKNOWN", "STORED"]


class CommandAck(WireMessage):
    command_id: UUID
    status: Literal["ACCEPTED", "EXECUTED", "FAILED"]
    reason: str | None = Field(default=None, max_length=80)
    enrollment: EnrollmentResult | None = None


def enrollment_seconds() -> int:
    seconds = int(environ.get("TCP_LOCK_ENROLLMENT_SECONDS", "60"))
    if not 10 <= seconds <= 120:
        raise ValueError("Enrollment deadline must be between 10 and 120 seconds")
    return seconds


def is_online(device: Device, now: datetime) -> bool:
    return bool(
        device.active
        and device.online
        and device.connection_id
        and device.last_seen
        and device.last_seen > now - timedelta(seconds=stale_after())
    )


def command_payload(command: DeviceCommand | None) -> dict | None:
    if command is None:
        return None
    status = "PENDING" if command.status == "ACCEPTED" and command.kind == "REMOTE_UNLOCK" else command.status
    deadline = command.enrollment_deadline if status == "ACCEPTED" else command.expires_at
    return {
        "id": str(command.id),
        "status": status,
        "reason": command.reason or None,
        "expiresAt": int((deadline or command.expires_at).timestamp() * 1000),
    }


def latest_commands(db: Session, device_id: str) -> dict:
    return {
        key: command_payload(
            db.scalar(
                select(DeviceCommand)
                .where(DeviceCommand.device_id == device_id, DeviceCommand.kind == kind)
                .order_by(DeviceCommand.at.desc(), DeviceCommand.id.desc())
                .limit(1)
            )
        )
        for key, kind in (("command", "REMOTE_UNLOCK"), ("enrollment", "ENROLL"))
    }


def expire_commands(db: Session, device_id: str, now: datetime) -> bool:
    expired = list(
        db.scalars(
            select(DeviceCommand).where(
                DeviceCommand.device_id == device_id,
                DeviceCommand.status.in_(INFLIGHT),
                or_(
                    and_(
                        DeviceCommand.status == "ACCEPTED",
                        DeviceCommand.enrollment_deadline.is_not(None),
                        DeviceCommand.enrollment_deadline <= now,
                    ),
                    and_(
                        or_(DeviceCommand.status == "PENDING", DeviceCommand.enrollment_deadline.is_(None)),
                        DeviceCommand.expires_at <= now,
                    ),
                ),
            )
        )
    )
    for command in expired:
        reason = command.reason or (
            "ENROLLMENT_TIMEOUT" if command.enrollment_deadline and command.status == "ACCEPTED" else "ACK_TIMEOUT"
        )
        command.status, command.reason, command.completed_at = "TIMEOUT", reason, now
    return bool(expired)


def receive_ack(db: Session, device: Device, ack: CommandAck, now: datetime) -> bool:
    command = db.get(DeviceCommand, ack.command_id)
    if command is None or command.device_id != device.id or command.connection_id != ack.connection_id:
        return False
    if ack.enrollment or (command.kind == "ENROLL" and ack.status != "ACCEPTED"):
        return False
    if command.status not in INFLIGHT or now >= command.expires_at:
        return False
    if command.status == ack.status:
        return False
    if ack.status == "ACCEPTED":
        if command.kind == "ENROLL":
            person = db.get(Person, command.user_id, with_for_update=True)
            db.refresh(command)
            if (
                not person or not person.active or not command.enrollment_deadline
                or command.status != "PENDING" or command.reason == "USER_DISABLED"
                or not command.at <= ack.timestamp < command.expires_at
            ):
                return False
        command.status = "ACCEPTED"
        return True

    reason = None if ack.status == "EXECUTED" else ack.reason or "DEVICE_ERROR"
    command.status, command.reason, command.completed_at = ("FAILED" if reason else "EXECUTED"), reason, now
    if not reason:
        db.add(
            AuditLog(
                admin_id=command.admin_id, action="REMOTE_UNLOCK_BY_ADMIN", target=f"{device.door_id}/{command.id}", at=now
            )
        )
    return True


def cancel_enrollments(db: Session, user_id: UUID) -> None:
    # Keep reservations until the device reports whether the slot was touched.
    db.execute(update(DeviceCommand).where(
        DeviceCommand.user_id == user_id, DeviceCommand.enrollment_slot_state == "RESERVED",
    ).values(reason="USER_DISABLED"))


def reconcile_enrollment(db: Session, device: Device, ack: CommandAck, now: datetime) -> tuple[bool, bool]:
    """Return whether to acknowledge durable processing and whether the database changed."""
    proof = ack.enrollment
    command = db.get(DeviceCommand, ack.command_id)
    if (
        not proof or not command or command.kind != "ENROLL" or not command.enrollment_deadline
        or command.device_id != device.id or device.connection_id != ack.connection_id
        or command.connection_id != proof.original_connection_id
        or command.user_id != proof.user_id or command.fingerprint_id != proof.fingerprint_id
        or not command.at <= proof.accepted_at < command.expires_at or proof.accepted_at > ack.timestamp
        or ack.status == "ACCEPTED"
    ):
        return False, False
    success = ack.status == "EXECUTED"
    if success:
        if (
            proof.slot_state != "STORED" or not proof.stored_at
            or not proof.accepted_at <= proof.stored_at < command.enrollment_deadline
            or proof.stored_at > min(now, ack.timestamp)
        ):
            return False, False
    elif proof.slot_state == "STORED" or proof.stored_at is not None:
        return False, False

    person = db.get(Person, proof.user_id, with_for_update=True)
    db.refresh(command)
    if command.enrollment_slot_state != "RESERVED":
        return command.enrollment_slot_state in {"MAPPED", "RELEASED", "QUARANTINED"}, False
    reason = "USER_DISABLED" if not person or not person.active or command.reason == "USER_DISABLED" else None
    if not success:
        reason = reason or ack.reason or "ENROLL_FAILED"
    elif reason is None:
        stmt = insert(Fingerprint).values(
            device_id=device.id, slot=proof.fingerprint_id, user_id=proof.user_id,
        ).on_conflict_do_nothing(index_elements=["device_id", "slot"]).returning(Fingerprint.slot)
        if db.scalar(stmt) is None:
            reason = "DUPLICATE_SLOT"
    if reason is None:
        command.enrollment_slot_state = "MAPPED"
        command.status = "EXECUTED"
        db.add(AuditLog(
            admin_id=command.admin_id, action="FINGERPRINT_ENROLLED", target=f"{device.door_id}/{command.id}", at=now,
        ))
    else:
        command.enrollment_slot_state = "RELEASED" if proof.slot_state == "UNCHANGED" else "QUARANTINED"
        command.status = "TIMEOUT" if reason == "ENROLLMENT_TIMEOUT" else "FAILED"
        db.add(AuditLog(
            admin_id=command.admin_id, action="ENROLL_FAILED", target=f"{device.door_id}/{command.id}/{reason}", at=now,
        ))
    command.reason, command.completed_at = reason, now
    return True, True


def prepare_command(
    db: Session,
    device: Device,
    *,
    admin_id: UUID,
    request_id: UUID,
    kind: str,
    now: datetime,
    transport_ready: bool,
    user_id: UUID | None = None,
    fingerprint_id: int | None = None,
) -> DeviceCommand:
    expire_commands(db, device.id, now)
    reason = None
    if not is_online(device, now) or not transport_ready:
        reason = "DEVICE_OFFLINE"
    elif kind == "REMOTE_UNLOCK":
        reason = PolicyService(db).remote_block(device.door_id, now)
        if reason is None and device.actuator_ok is not True:
            reason = "DEVICE_ERROR"
        if reason is None and device.applied_policy_version == 0:
            reason = "POLICY_NOT_READY"
    elif not fingerprint_id or not 1 <= fingerprint_id <= MAX_SLOT or user_id is None:
        reason = "INVALID_SLOT"
    elif device.sensor_ok is not True:
        reason = "DEVICE_ERROR"
    else:
        person = db.get(Person, user_id, with_for_update=True)
        if person is None or not person.active:
            reason = "USER_DISABLED"
        elif db.get(Fingerprint, (device.id, fingerprint_id)) is not None:
            reason = "DUPLICATE_SLOT"
        elif db.scalar(select(DeviceCommand.id).where(
            DeviceCommand.device_id == device.id, DeviceCommand.fingerprint_id == fingerprint_id,
            DeviceCommand.enrollment_slot_state.in_(("RESERVED", "QUARANTINED")),
        )) is not None:
            reason = "SLOT_RECONCILIATION_REQUIRED"
    command = DeviceCommand(
        request_id=request_id,
        device_id=device.id,
        connection_id=device.connection_id,
        admin_id=admin_id,
        kind=kind,
        status="DENIED" if reason else "PENDING",
        reason=reason,
        at=now,
        completed_at=now if reason else None,
        expires_at=now + COMMAND_TTL,
        user_id=user_id,
        fingerprint_id=fingerprint_id,
        enrollment_deadline=now + timedelta(seconds=enrollment_seconds()) if kind == "ENROLL" else None,
        enrollment_slot_state="RESERVED" if kind == "ENROLL" and not reason else None,
    )
    db.add(command)
    db.flush()
    db.add(
        AuditLog(
            admin_id=admin_id,
            action=f"{kind}_{'DENIED' if reason else 'REQUESTED'}",
            target=f"{device.door_id}/{command.id}" + (f"/{reason}" if reason else ""),
            at=now,
        )
    )
    return command
