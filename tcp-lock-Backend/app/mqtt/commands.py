from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.mqtt import DeviceCommand
from app.models.schema import AuditLog, Device, Fingerprint, Person
from app.mqtt.wire import MAX_SLOT, WireMessage, stale_after
from app.services.policy import PolicyService

INFLIGHT = ("PENDING", "ACCEPTED")
COMMAND_TTL = timedelta(seconds=5)


class CommandAck(WireMessage):
    command_id: UUID
    status: Literal["ACCEPTED", "EXECUTED", "FAILED"]
    reason: str | None = Field(default=None, max_length=80)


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
    status = "PENDING" if command.status == "ACCEPTED" else command.status
    return {
        "id": str(command.id),
        "status": status,
        "reason": command.reason or None,
        "expiresAt": int(command.expires_at.timestamp() * 1000),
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
                DeviceCommand.expires_at <= now,
            )
        )
    )
    for command in expired:
        command.status, command.reason, command.completed_at = "TIMEOUT", "ACK_TIMEOUT", now
    return bool(expired)


def receive_ack(db: Session, device: Device, ack: CommandAck, now: datetime) -> bool:
    command = db.get(DeviceCommand, ack.command_id)
    if command is None or command.device_id != device.id or command.connection_id != ack.connection_id:
        return False
    if command.status not in INFLIGHT or now >= command.expires_at:
        return False
    if command.status == ack.status:
        return False
    if ack.status == "ACCEPTED":
        command.status = "ACCEPTED"
        return True

    reason = None if ack.status == "EXECUTED" else ack.reason or "DEVICE_ERROR"
    if reason is None and command.kind == "ENROLL":
        person = db.get(Person, command.user_id, with_for_update=True)
        if not person or not person.active:
            reason = "USER_DISABLED"
        else:
            stmt = (
                insert(Fingerprint)
                .values(
                    device_id=device.id,
                    slot=command.fingerprint_id,
                    user_id=person.id,
                )
                .on_conflict_do_nothing(index_elements=["device_id", "slot"])
                .returning(Fingerprint.slot)
            )
            if db.scalar(stmt) is None:
                reason = "DUPLICATE_SLOT"
    command.status, command.reason, command.completed_at = ("FAILED" if reason else "EXECUTED"), reason, now
    if not reason:
        action = "REMOTE_UNLOCK_BY_ADMIN" if command.kind == "REMOTE_UNLOCK" else "FINGERPRINT_ENROLLED"
        db.add(
            AuditLog(
                admin_id=command.admin_id, action=action, target=f"{device.door_id}/{command.id}", at=now
            )
        )
    return True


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
