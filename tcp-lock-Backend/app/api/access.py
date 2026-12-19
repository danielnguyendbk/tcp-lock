from datetime import date, datetime, time, timedelta
from os import environ
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select

from app.api.auth import CurrentAdmin, Db
from app.models.schema import AccessLog, Admin, AuditLog, Device, Door
from app.mqtt.commands import is_online
from app.mqtt.wire import utc_now
from app.services.edge import events as edge_events
from app.services.edge import projection as edge_projection

LOCAL_ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
DEFAULT_DOOR = environ.get("TCP_LOCK_DOOR_ID", "DOOR-001")
AccessResult = Literal["GRANTED", "DENIED", "PENDING", "ERROR"]
router = APIRouter(tags=["access"])


def find_active_door(db: Db, door_id: str) -> Door:
    door = db.get(Door, door_id)
    if not door:
        raise HTTPException(404, "Không tìm thấy cửa.")
    device = db.scalar(select(Device).where(Device.door_id == door_id))
    if not door.active or not device or not device.active:
        raise HTTPException(409, "Cửa hoặc thiết bị đã bị vô hiệu hóa.")
    return door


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
            "details": item.details,
        }
        for item, username in db.execute(query.offset(offset).limit(limit))
    ]


@router.get("/users")
def list_users(db: Db, _admin: CurrentAdmin, door_id: str = DEFAULT_DOOR):
    device = db.scalar(select(Device).where(Device.door_id == door_id))
    return device.edge_snapshot["people"] if device and device.edge_snapshot else []


@router.get("/logs")
def read_logs(
    db: Db,
    _admin: CurrentAdmin,
    door_id: str = DEFAULT_DOOR,
    actor: str = Query("", max_length=100),
    result: AccessResult | None = None,
    day: date | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    device = db.scalar(select(Device).where(Device.door_id == door_id))
    if device and device.edge_snapshot:
        return edge_events(db, device, actor, result, day, limit, offset)
    return access_events(db, door_id=door_id, actor=actor, result=result, day=day, limit=limit, offset=offset)


@router.get("/audit")
def read_audit(
    db: Db, _admin: CurrentAdmin, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)
):
    return audit_events(db, limit, offset)


@router.get("/snapshot")
def read_snapshot(request: Request, db: Db, _admin: CurrentAdmin, door_id: str = DEFAULT_DOOR):
    door = db.get(Door, door_id)
    device = db.scalar(select(Device).where(Device.door_id == door_id))
    if not door or not device:
        raise HTTPException(404, "Không tìm thấy cửa hoặc thiết bị.")
    bridge = request.app.state.bridge
    online = bool(bridge and bridge.ready.is_set() and is_online(device, utc_now()))
    if device.edge_snapshot:
        return edge_projection(db, device, door, online)
    return {
        "localFirst": False,
        "door": {
            "id": door.id,
            "deviceId": device.id,
            "name": door.name,
            "location": door.location,
            "online": False,
            "lastSeen": device.last_seen,
            "position": device.position,
            "actuator": device.actuator,
            "mode": None,
            "dual": False,
            "firmware": device.firmware,
            "sensorOk": device.sensor_ok,
            "actuatorOk": device.actuator_ok,
        },
        "people": [],
        "fingerprints": [],
        "events": access_events(db, door_id=door_id),
        "alerts": [],
        "audit": audit_events(db, 100),
    }
