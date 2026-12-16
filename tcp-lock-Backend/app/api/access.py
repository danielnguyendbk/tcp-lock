from datetime import date, datetime, time, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.api.auth import CurrentAdmin, Db
from app.engines.policy import LOCAL_ZONE
from app.models.schema import (
    AccessLog,
    Admin,
    AuditLog,
    Device,
    Door,
    Fingerprint,
    Permission,
    Person,
    PinCredential,
    Schedule,
)
from app.mqtt.commands import is_online, latest_commands
from app.mqtt.wire import compute_pin_digest, utc_now
from app.services.policy_view import policy_projection

router = APIRouter(tags=["access"])
DEFAULT_DOOR = "DOOR-001"
AccessResult = Literal["GRANTED", "DENIED", "PENDING", "ERROR"]


class PersonInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    code: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
    name: str = Field(min_length=1, max_length=100)
    active: bool = True


class PermissionInput(BaseModel):
    allow: bool


class PinInput(BaseModel):
    pin: str = Field(pattern=r"^\d{4,8}$")


class ScheduleInput(BaseModel):
    days: list[int] = Field(min_length=1, max_length=7)
    start: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    end: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")


def person_payload(person: Person):
    return {"id": person.id, "code": person.code, "name": person.name, "active": person.active}


def schedule_payload(schedule: Schedule):
    return {
        "id": schedule.id,
        "userId": schedule.user_id,
        "doorId": schedule.door_id,
        "days": schedule.days,
        "start": schedule.start_time.strftime("%H:%M"),
        "end": schedule.end_time.strftime("%H:%M"),
    }


def find_person(db: Db, user_id: UUID) -> Person:
    person = db.get(Person, user_id, with_for_update=True)
    if not person:
        raise HTTPException(404, "Không tìm thấy người dùng.")
    return person


def find_active_door(db: Db, door_id: str) -> Door:
    door = db.get(Door, door_id)
    if not door:
        raise HTTPException(404, "Không tìm thấy cửa.")
    device = db.scalar(select(Device).where(Device.door_id == door_id))
    if not door.active or not device or not device.active:
        raise HTTPException(409, "Cửa hoặc thiết bị đã bị vô hiệu hóa.")
    return door


def record(db: Db, admin: Admin, action: str, target: str):
    db.add(AuditLog(admin_id=admin.id, action=action, target=target))


def commit_person(db: Db):
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if getattr(error.orig, "sqlstate", None) == "23505":
            raise HTTPException(409, "Mã người dùng đã tồn tại.") from error
        raise


@router.post("/users", status_code=201)
def create_user(payload: PersonInput, db: Db, admin: CurrentAdmin):
    person = Person(code=payload.code.upper(), name=payload.name, active=payload.active)
    db.add(person)
    record(db, admin, "USER_CREATED", person.code)
    commit_person(db)
    return person_payload(person)


@router.get("/users")
def list_users(db: Db, _admin: CurrentAdmin):
    return [person_payload(person) for person in db.scalars(select(Person).order_by(Person.code))]


@router.put("/users/{user_id}")
def update_user(user_id: UUID, payload: PersonInput, db: Db, admin: CurrentAdmin):
    person = find_person(db, user_id)
    action = "USER_UPDATED"
    if person.active != payload.active:
        action = "USER_ENABLED" if payload.active else "USER_DISABLED"
    person.code, person.name, person.active = payload.code.upper(), payload.name, payload.active
    record(db, admin, action, person.code)
    commit_person(db)
    return person_payload(person)


@router.delete("/users/{user_id}", status_code=204)
def disable_user(user_id: UUID, db: Db, admin: CurrentAdmin):
    person = find_person(db, user_id)
    if person.active:
        person.active = False
        record(db, admin, "USER_DISABLED", person.code)
    db.commit()


@router.put("/doors/{door_id}/permissions/{user_id}", status_code=204)
def save_permission(door_id: str, user_id: UUID, payload: PermissionInput, db: Db, admin: CurrentAdmin):
    find_active_door(db, door_id)
    person = find_person(db, user_id)
    stmt = insert(Permission).values(door_id=door_id, user_id=user_id, allow=payload.allow)
    db.execute(
        stmt.on_conflict_do_update(index_elements=["user_id", "door_id"], set_={"allow": payload.allow})
    )
    record(
        db, admin, "PERMISSION_ALLOWED" if payload.allow else "PERMISSION_DENIED", f"{door_id}/{person.code}"
    )
    db.commit()


@router.delete("/doors/{door_id}/permissions/{user_id}", status_code=204)
def remove_permission(door_id: str, user_id: UUID, db: Db, admin: CurrentAdmin):
    person = find_person(db, user_id)
    permission = db.get(Permission, (user_id, door_id))
    if permission:
        db.delete(permission)
        record(db, admin, "PERMISSION_REMOVED", f"{door_id}/{person.code}")
    db.commit()


@router.put("/doors/{door_id}/pins/{user_id}", status_code=204)
def save_pin(door_id: str, user_id: UUID, payload: PinInput, db: Db, admin: CurrentAdmin):
    find_active_door(db, door_id)
    person = find_person(db, user_id)
    if not person.active:
        raise HTTPException(409, "Người dùng đã bị vô hiệu hóa.")
    digest = compute_pin_digest(payload.pin)
    conflict = db.scalar(
        select(PinCredential.user_id).where(
            PinCredential.door_id == door_id,
            PinCredential.pin_digest == digest,
            PinCredential.user_id != user_id,
        )
    )
    if conflict is not None:
        raise HTTPException(409, "Mã PIN này đã được gán cho người dùng khác tại cửa này.")
    now = utc_now()
    stmt = insert(PinCredential).values(
        door_id=door_id, user_id=user_id, pin_digest=digest, updated_at=now
    )
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=["door_id", "user_id"],
            set_={"pin_digest": digest, "updated_at": now},
        )
    )
    record(db, admin, "PIN_SET", f"{door_id}/{person.code}")
    db.commit()


@router.delete("/doors/{door_id}/pins/{user_id}", status_code=204)
def remove_pin(door_id: str, user_id: UUID, db: Db, admin: CurrentAdmin):
    find_active_door(db, door_id)
    person = find_person(db, user_id)
    credential = db.get(PinCredential, (door_id, user_id))
    if credential:
        db.delete(credential)
        record(db, admin, "PIN_REMOVED", f"{door_id}/{person.code}")
    db.commit()


def schedule_window(payload: ScheduleInput):
    start, end = time.fromisoformat(payload.start), time.fromisoformat(payload.end)
    if (
        start >= end
        or len(set(payload.days)) != len(payload.days)
        or any(day not in range(7) for day in payload.days)
    ):
        raise HTTPException(422, "Chọn các ngày khác nhau và giờ kết thúc sau giờ bắt đầu.")
    return start, end


def require_allow(db: Db, door_id: str, user_id: UUID):
    find_active_door(db, door_id)
    person = find_person(db, user_id)
    permission = db.get(Permission, (user_id, door_id))
    if not permission or not permission.allow:
        raise HTTPException(409, "Người dùng cần có quyền vào cửa.")
    return person


@router.post("/doors/{door_id}/permissions/{user_id}/schedules", status_code=201)
def create_schedule(door_id: str, user_id: UUID, payload: ScheduleInput, db: Db, admin: CurrentAdmin):
    start, end = schedule_window(payload)
    person = require_allow(db, door_id, user_id)
    schedule = Schedule(user_id=user_id, door_id=door_id, days=payload.days, start_time=start, end_time=end)
    db.add(schedule)
    db.flush()
    record(db, admin, "SCHEDULE_CREATED", f"{door_id}/{person.code}/{schedule.id}")
    db.commit()
    return schedule_payload(schedule)


@router.put("/schedules/{schedule_id}")
def update_schedule(schedule_id: UUID, payload: ScheduleInput, db: Db, admin: CurrentAdmin):
    start, end = schedule_window(payload)
    identity = db.execute(
        select(Schedule.user_id, Schedule.door_id).where(Schedule.id == schedule_id)
    ).first()
    if not identity:
        raise HTTPException(404, "Không tìm thấy lịch.")
    person = require_allow(db, identity.door_id, identity.user_id)
    schedule = db.get(Schedule, schedule_id, with_for_update=True)
    if not schedule:
        raise HTTPException(404, "Không tìm thấy lịch.")
    schedule.days, schedule.start_time, schedule.end_time = payload.days, start, end
    record(db, admin, "SCHEDULE_UPDATED", f"{schedule.door_id}/{person.code}/{schedule.id}")
    db.commit()
    return schedule_payload(schedule)


@router.delete("/schedules/{schedule_id}", status_code=204)
def remove_schedule(schedule_id: UUID, db: Db, admin: CurrentAdmin):
    identity = db.scalar(select(Schedule.user_id).where(Schedule.id == schedule_id))
    if identity:
        find_person(db, identity)
        schedule = db.get(Schedule, schedule_id, with_for_update=True)
        if schedule:
            db.delete(schedule)
            record(db, admin, "SCHEDULE_REMOVED", str(schedule_id))
    db.commit()


def today_counts(db: Db, door_id: str):
    day = datetime.now(LOCAL_ZONE).date()
    start = datetime.combine(day, time.min, LOCAL_ZONE)
    total, granted, denied = db.execute(
        select(
            func.count(),
            func.count().filter(AccessLog.result == "GRANTED"),
            func.count().filter(AccessLog.result == "DENIED"),
        ).where(AccessLog.door_id == door_id, AccessLog.at >= start, AccessLog.at < start + timedelta(days=1))
    ).one()
    return {"total": total, "granted": granted, "denied": denied}


def access_events(
    db: Db,
    *,
    door_id: str | None = None,
    actor: str = "",
    result: AccessResult | None = None,
    day: date | None = None,
    limit: int = 100,
    offset: int = 0,
):
    query = select(AccessLog)
    if door_id:
        query = query.where(AccessLog.door_id == door_id)
    if actor:
        query = query.where(AccessLog.actor.icontains(actor, autoescape=True))
    if result:
        query = query.where(AccessLog.result == result)
    if day:
        start = datetime.combine(day, time.min, LOCAL_ZONE)
        query = query.where(AccessLog.at >= start, AccessLog.at < start + timedelta(days=1))
    events = db.scalars(
        query.order_by(AccessLog.at.desc(), AccessLog.event_id.desc()).offset(offset).limit(limit)
    )
    return [
        {
            "id": event.event_id,
            "actor": event.actor,
            "doorId": event.door_id,
            "at": event.at,
            "result": event.result,
            "reason": event.reason,
            "source": event.source,
            "authMethod": event.auth_method,
            "approverIds": [key for key in (event.approver_1_id, event.approver_2_id) if key is not None],
        }
        for event in events
    ]


def audit_events(db: Db, limit: int, offset: int = 0):
    query = select(AuditLog, Admin.username).outerjoin(Admin).order_by(AuditLog.at.desc(), AuditLog.id.desc())
    return [
        {
            "id": item.id,
            "at": item.at,
            "action": item.action,
            "target": item.target,
            "actor": username or "Hệ thống",
        }
        for item, username in db.execute(query.offset(offset).limit(limit))
    ]


@router.get("/logs")
def read_logs(
    db: Db,
    _admin: CurrentAdmin,
    door_id: str | None = None,
    actor: str = Query("", max_length=100),
    result: AccessResult | None = None,
    day: date | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    return access_events(db, door_id=door_id, actor=actor, result=result, day=day, limit=limit, offset=offset)


@router.get("/audit")
def read_audit(
    db: Db, _admin: CurrentAdmin, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)
):
    return audit_events(db, limit, offset)


@router.get("/snapshot")
def read_snapshot(request: Request, db: Db, admin: CurrentAdmin, door_id: str = DEFAULT_DOOR):
    door = db.get(Door, door_id)
    device = db.scalar(select(Device).where(Device.door_id == door_id))
    if not door or not device:
        raise HTTPException(404, "Không tìm thấy cửa hoặc thiết bị.")
    policy = policy_projection(db, door_id)
    bridge = request.app.state.bridge
    online = bool(bridge and bridge.ready.is_set() and is_online(device, utc_now()))
    return {
        "door": {
            "id": door.id,
            "name": door.name,
            "location": door.location,
            "deviceId": device.id,
            "position": device.position,
            "actuator": device.actuator,
            "lastSeen": device.last_seen,
            "online": online,
            "firmware": device.firmware,
            "policyVersion": device.applied_policy_version or None,
            "virtual": bool(device.firmware and device.firmware.startswith(("python-sim/", "wokwi-esp32/"))),
            "sensorOk": device.sensor_ok,
            "actuatorOk": device.actuator_ok,
            "mode": policy["security"]["mode"],
            "dual": policy["security"]["dual"],
            "cooldownUntil": policy["security"]["cooldownUntil"],
        },
        "people": list_users(db, admin),
        "fingerprints": [
            {"slot": fp.slot, "userId": fp.user_id, "deviceId": fp.device_id}
            for fp in db.scalars(
                select(Fingerprint).where(Fingerprint.device_id == device.id).order_by(Fingerprint.slot)
            )
        ],
        "pins": [
            {"userId": pin.user_id, "doorId": pin.door_id, "updatedAt": pin.updated_at}
            for pin in db.scalars(
                select(PinCredential).where(PinCredential.door_id == door_id).order_by(PinCredential.user_id)
            )
        ],
        "permissions": [
            {"userId": rule.user_id, "doorId": rule.door_id, "allow": rule.allow}
            for rule in db.scalars(
                select(Permission).where(Permission.door_id == door_id).order_by(Permission.user_id)
            )
        ],
        "schedules": [
            schedule_payload(schedule)
            for schedule in db.scalars(
                select(Schedule).where(Schedule.door_id == door_id).order_by(Schedule.start_time)
            )
        ],
        "temporary": policy["temporary"],
        "events": access_events(db, door_id=door_id),
        "alerts": policy["alerts"],
        "approval": policy["approval"],
        "risk": policy["risk"],
        "audit": audit_events(db, 100),
        "today": today_counts(db, door_id),
        **latest_commands(db, device.id),
    }
