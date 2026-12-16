from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime, BaseModel, Field, StrictBool
from sqlalchemy import select

from app.api.access import find_active_door, find_person, record
from app.api.auth import CurrentAdmin, Db
from app.engines.policy import Mode
from app.models.policy import SecurityAlert, TemporaryAccess
from app.models.schema import Device, Fingerprint, PinCredential
from app.services.policy import PolicyService

router = APIRouter(tags=["policy"])


class TemporaryInput(BaseModel):
    user_id: UUID = Field(alias="userId")
    start: AwareDatetime
    end: AwareDatetime


class SecurityInput(BaseModel):
    mode: Mode
    dual: StrictBool


@router.post("/doors/{door_id}/temporary-access", status_code=201)
def create_temporary(door_id: str, payload: TemporaryInput, db: Db, admin: CurrentAdmin):
    if payload.start >= payload.end:
        raise HTTPException(422, "Thời điểm hết hạn phải sau lúc bắt đầu.")
    find_active_door(db, door_id)
    person = find_person(db, payload.user_id)
    mapping = db.scalar(
        select(Fingerprint.slot)
        .join(Device)
        .where(Device.door_id == door_id, Fingerprint.user_id == person.id)
        .limit(1)
    )
    has_pin = db.get(PinCredential, (door_id, person.id)) is not None
    if not person.active or (mapping is None and not has_pin):
        raise HTTPException(409, "Người dùng cần đang hoạt động và có vân tay hoặc mã PIN tại cửa này.")
    grant = TemporaryAccess(
        door_id=door_id,
        user_id=person.id,
        start_at=payload.start.astimezone(UTC),
        end_at=payload.end.astimezone(UTC),
    )
    db.add(grant)
    db.flush()
    grant_id = grant.id
    record(db, admin, "TEMP_ACCESS_CREATED", f"{door_id}/{person.code}/{grant_id}")
    db.commit()
    return {"id": grant_id}


@router.delete("/temporary-access/{grant_id}", status_code=204)
def revoke_temporary(grant_id: UUID, db: Db, admin: CurrentAdmin):
    owner_id = db.scalar(select(TemporaryAccess.user_id).where(TemporaryAccess.id == grant_id))
    if owner_id is None:
        raise HTTPException(404, "Không tìm thấy quyền tạm thời.")
    person = find_person(db, owner_id)
    grant = db.get(TemporaryAccess, grant_id)
    if grant.revoked_at is None:
        grant.revoked_at = datetime.now(UTC)
        record(db, admin, "TEMP_ACCESS_REVOKED", f"{grant.door_id}/{person.code}/{grant_id}")
    db.commit()


@router.put("/doors/{door_id}/security", status_code=204)
def update_security(door_id: str, payload: SecurityInput, db: Db, admin: CurrentAdmin):
    find_active_door(db, door_id)
    service = PolicyService(db)
    service.set_security(service.lock(door_id), payload.mode, payload.dual, datetime.now(UTC), admin.id)
    db.commit()


@router.post("/alerts/{alert_id}/resolve", status_code=204)
def resolve_alert(alert_id: UUID, db: Db, admin: CurrentAdmin):
    door_id = db.scalar(select(SecurityAlert.door_id).where(SecurityAlert.id == alert_id))
    if door_id is None:
        raise HTTPException(404, "Không tìm thấy cảnh báo.")
    service = PolicyService(db)
    service.lock(door_id)
    alert = db.get(SecurityAlert, alert_id, populate_existing=True)
    if alert.resolved_at is None:
        device = service.device_for_door(door_id)
        if alert.kind == "DOOR_LEFT_OPEN" and (device is None or device.position != "CLOSED"):
            raise HTTPException(409, "Cần cảm biến xác nhận cửa đã đóng.")
        alert.resolved_at = datetime.now(UTC)
        record(db, admin, "SECURITY_ALERT_RESOLVED", f"{door_id}/{alert.kind}/{alert_id}")
    db.commit()
