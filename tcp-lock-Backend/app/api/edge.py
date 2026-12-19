from datetime import timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool
from sqlalchemy import select

from app.api.access import find_active_door
from app.api.auth import CurrentAdmin, Db, verify_admin_password
from app.models.mqtt import DeviceCommand
from app.models.schema import AuditLog, Device
from app.mqtt.commands import COMMAND_TTL, INFLIGHT, command_payload, expire_commands, is_online
from app.mqtt.wire import envelope, utc_now
from app.services.operating import OperatingSettings

router = APIRouter(tags=["local-first"])


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class PersonChange(Payload):
    action: Literal["SAVE_USER"]
    user: UUID | None = None
    name: str = Field(min_length=1, max_length=100)
    active: StrictBool


class Enroll(Payload):
    action: Literal["ENROLL"]
    user: UUID
    slot: int = Field(default=0, ge=0, le=65535, strict=True)


class PrintChange(Payload):
    action: Literal["DELETE_PRINT"]
    user: UUID
    slot: int = Field(ge=1, le=65535, strict=True)


class Security(Payload):
    action: Literal["SECURITY"]
    dual: StrictBool
    mode: Literal["NORMAL", "ELEVATED", "LOCKDOWN"]


class Operating(Payload):
    action: Literal["OPERATING"]
    settings: OperatingSettings


class Pin(Payload):
    action: Literal["PIN"]
    pin_type: Literal["ADMIN", "UNLOCK"]
    pin: SecretStr
    current: SecretStr
    password: SecretStr


class Remote(Payload):
    action: Literal["REMOTE_UNLOCK"]


class Resolve(Payload):
    action: Literal["RESOLVE"]
    alert: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")


class Change(Payload):
    requestId: UUID
    expected_revision: int = Field(ge=1, strict=True)
    change: Annotated[
        PersonChange | Enroll | PrintChange | Security | Operating | Pin | Remote | Resolve,
        Field(discriminator="action"),
    ]


@router.post("/doors/{door_id}/commands/local", status_code=202)
def change(door_id: str, payload: Change, request: Request, db: Db, admin: CurrentAdmin):
    find_active_door(db, door_id)
    device = db.scalar(select(Device).where(Device.door_id == door_id).with_for_update())
    action = payload.change.action
    old = db.scalar(
        select(DeviceCommand).where(
            DeviceCommand.admin_id == admin.id, DeviceCommand.request_id == payload.requestId
        )
    )
    metadata = payload.change.model_dump(mode="json", exclude={"password", "pin", "current"})
    if old:
        if (
            (old.device_id, old.edge_action, old.expected_revision)
            != (
                device.id,
                action,
                payload.expected_revision,
            )
            or old.request_metadata != metadata
            or isinstance(payload.change, Pin)
        ):
            raise HTTPException(409, "Mã lệnh đã sử dụng.")
        return command_payload(old)
    now = utc_now()
    bridge = request.app.state.bridge
    if not bridge or not bridge.ready.is_set() or not is_online(device, now):
        raise HTTPException(409, "Thiết bị ngoại tuyến. Yêu cầu chưa được gửi.")
    if device.id != bridge.settings.device_id:
        raise HTTPException(409, "Thiết bị chưa có kênh điều khiển trong tiến trình này.")
    state = device.edge_snapshot
    if not state or state["revision"] != payload.expected_revision:
        raise HTTPException(409, "Phiên bản dữ liệu tại khóa đã thay đổi hoặc chưa sẵn sàng.")
    if action == "REMOTE_UNLOCK" and (
        state["mode"] != "NORMAL"
        or state["dual"]
        or device.heartbeat_at + timedelta(seconds=state["cooldown"]) > now
    ):
        raise HTTPException(409, "Chính sách tại khóa chặn mở từ xa.")
    expire_commands(db, device.id, now)
    db.flush()
    if db.scalar(
        select(DeviceCommand.id).where(
            DeviceCommand.device_id == device.id, DeviceCommand.status.in_(INFLIGHT)
        )
    ):
        raise HTTPException(409, "Đang chờ kết quả lệnh trước.")
    args = payload.change.model_dump(mode="json", exclude={"password", "pin", "current", "action"})
    if isinstance(payload.change, Pin):
        if not bridge.settings.ca_file or request.url.scheme != "https":
            raise HTTPException(409, "Đổi PIN qua web yêu cầu HTTPS và MQTT qua TLS.")
        pin = payload.change.pin.get_secret_value()
        if not 6 <= len(pin) <= 8 or not pin.isascii() or not pin.isdigit():
            raise HTTPException(422, "PIN phải gồm 6–8 chữ số.")
        verify_admin_password(
            db, admin, payload.change.password.get_secret_value(), now, reauthenticate=True
        )
        args.update(pin=pin, current=payload.change.current.get_secret_value())
    cmd = DeviceCommand(
        request_id=payload.requestId,
        device_id=device.id,
        admin_id=admin.id,
        kind="EDGE",
        edge_action=action,
        request_metadata=metadata,
        expected_revision=payload.expected_revision,
        status="PENDING",
        connection_id=device.connection_id,
        at=now,
        expires_at=now + COMMAND_TTL,
        enrollment_deadline=now + timedelta(seconds=60) if action in ("ENROLL", "DELETE_PRINT") else None,
    )
    db.add(cmd)
    db.flush()
    db.add(AuditLog(admin_id=admin.id, action=action + "_REQUESTED", target=f"{device.id}/{cmd.id}"))
    body = envelope(
        device.id,
        device.connection_id,
        kind="EDGE",
        command_id=str(cmd.id),
        action=action,
        args=args,
        expected_revision=payload.expected_revision,
        expires_at=cmd.expires_at.isoformat(),
        complete_by=cmd.enrollment_deadline.isoformat() if cmd.enrollment_deadline else None,
    )
    db.commit()
    bridge.publish_command(cmd, edge_body=body)
    return command_payload(cmd)
