from datetime import datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models.mqtt import DeviceCommand
from app.models.schema import Device
from app.mqtt.wire import stale_after

INFLIGHT = ("PENDING", "ACCEPTED")
COMMAND_TTL = timedelta(seconds=5)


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
    status = (
        "PENDING"
        if command.status == "ACCEPTED"
        and (command.kind == "REMOTE_UNLOCK" or command.edge_action == "REMOTE_UNLOCK")
        else command.status
    )
    deadline = command.enrollment_deadline if status == "ACCEPTED" else command.expires_at
    return {
        "id": str(command.id),
        "status": status,
        "reason": command.reason or None,
        "expiresAt": int((deadline or command.expires_at).timestamp() * 1000),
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
            "ENROLLMENT_TIMEOUT"
            if command.edge_action in ("ENROLL", "DELETE_PRINT") and command.status == "ACCEPTED"
            else "ACK_TIMEOUT"
        )
        command.status, command.reason, command.completed_at = "TIMEOUT", reason, now
    return bool(expired)
