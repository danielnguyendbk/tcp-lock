from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.access import find_active_door
from app.api.auth import CurrentAdmin, Db
from app.core.database import engine
from app.models.mqtt import DeviceCommand
from app.models.schema import AuditLog, Device, Person
from app.mqtt.commands import INFLIGHT, command_payload, expire_commands, is_online, prepare_command
from app.mqtt.wire import MAX_SLOT, utc_now
from app.services.policy import PolicyService

router = APIRouter(tags=["device"])


class CommandInput(BaseModel):
    request_id: UUID = Field(alias="requestId")


class FingerprintInput(CommandInput):
    fingerprint_id: Annotated[int, Field(ge=1, le=MAX_SLOT, alias="fingerprintId", strict=True)]


class EnrollmentInput(FingerprintInput):
    user_id: UUID = Field(alias="userId")


def send_command(
    door_id: str,
    payload: CommandInput,
    request: Request,
    db: Db,
    admin: CurrentAdmin,
    kind: str,
):
    find_active_door(db, door_id)
    PolicyService(db).lock(door_id)
    device = db.scalar(select(Device).where(Device.door_id == door_id))
    user_id = payload.user_id if isinstance(payload, EnrollmentInput) else None
    fingerprint_id = payload.fingerprint_id if isinstance(payload, FingerprintInput) else None
    old = db.scalar(
        select(DeviceCommand).where(
            DeviceCommand.admin_id == admin.id,
            DeviceCommand.request_id == payload.request_id,
        )
    )
    if old:
        if (old.device_id, old.kind, old.user_id, old.fingerprint_id) != (
            device.id,
            kind,
            user_id,
            fingerprint_id,
        ):
            raise HTTPException(409, "Mã yêu cầu đã dùng với dữ liệu khác.")
        return command_payload(old)
    if user_id is not None and db.get(Person, user_id) is None:
        raise HTTPException(404, "Không tìm thấy người dùng.")
    now = utc_now()
    expire_commands(db, device.id, now)
    if db.scalar(
        select(DeviceCommand.id).where(
            DeviceCommand.device_id == device.id,
            DeviceCommand.status.in_(INFLIGHT),
        )
    ):
        raise HTTPException(409, "Thiết bị đang xử lý một lệnh khác.")
    bridge = request.app.state.bridge
    command = prepare_command(
        db,
        device,
        admin_id=admin.id,
        request_id=payload.request_id,
        kind=kind,
        now=now,
        transport_ready=bool(bridge and bridge.ready.is_set()),
        user_id=user_id,
        fingerprint_id=fingerprint_id,
    )
    result = command_payload(command)
    command_id = command.id
    db.commit()
    if result["status"] == "PENDING":
        return dispatch(door_id, command_id, bridge, getattr(request.app.state, "ai", None))
    return result


def dispatch(door_id, command_id, bridge, ai_manager=None):
    # Only the creating HTTP request dispatches a command. Check policy again at publication time.
    with Session(engine()) as db, db.begin():
        policy = PolicyService(db)
        policy.lock(door_id)
        command = db.get(DeviceCommand, command_id)
        now = utc_now()
        expire_commands(db, command.device_id, now)
        if command.status not in INFLIGHT:
            return command_payload(command)
        device = db.get(Device, command.device_id)
        reason = None
        if (
            not bridge.ready.is_set()
            or not is_online(device, now)
            or device.connection_id != command.connection_id
        ):
            reason = "DEVICE_OFFLINE"
        elif command.kind == "REMOTE_UNLOCK":
            reason = policy.remote_block(door_id, now)
        elif command.kind == "REMOTE_LOCK" and device.position != "CLOSED":
            reason = "DOOR_OPEN"
        if reason:
            command.status, command.reason, command.completed_at = "DENIED", reason, now
            db.add(
                AuditLog(
                    admin_id=command.admin_id,
                    action=command.kind + "_DENIED",
                    target=f"{door_id}/{command.id}/{reason}",
                    at=now,
                )
            )
        else:
            bridge.publish_command(command)
            if command.kind == "REMOTE_UNLOCK" and ai_manager is not None:
                info = ai_manager.create_access_session_in_db(db, door_id, command.id, "REMOTE_UNLOCK")
                ai_manager.activate_worker_session(info)
        return command_payload(command)


@router.post("/doors/{door_id}/commands/unlock", status_code=202)
def unlock(door_id: str, payload: CommandInput, request: Request, db: Db, admin: CurrentAdmin):
    return send_command(door_id, payload, request, db, admin, "REMOTE_UNLOCK")


@router.post("/doors/{door_id}/commands/enroll", status_code=202)
def enroll(door_id: str, payload: EnrollmentInput, request: Request, db: Db, admin: CurrentAdmin):
    return send_command(door_id, payload, request, db, admin, "ENROLL")


@router.post("/doors/{door_id}/commands/delete-fingerprint", status_code=202)
def delete_fingerprint(door_id: str, payload: FingerprintInput, request: Request, db: Db, admin: CurrentAdmin):
    return send_command(door_id, payload, request, db, admin, "DELETE_FINGERPRINT")


@router.post("/doors/{door_id}/commands/lock", status_code=202)
def lock(door_id: str, payload: CommandInput, request: Request, db: Db, admin: CurrentAdmin):
    return send_command(door_id, payload, request, db, admin, "REMOTE_LOCK")
