from datetime import timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, model_validator
from sqlalchemy import select

from app.models.edge import EdgeEvent
from app.models.mqtt import DeviceCommand
from app.models.schema import AuditLog
from app.services.operating import OperatingSettings

Code = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")]
Count = Annotated[int, Field(ge=0, le=2147483647, strict=True)]


class Public(BaseModel):
    model_config = ConfigDict(extra="forbid")


class User(Public):
    id: UUID
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(max_length=100)
    active: StrictBool


class Binding(Public):
    slot: int = Field(ge=1, le=65535, strict=True)
    userId: UUID


class Receipt(Public):
    id: UUID
    status: Literal["ACCEPTED", "EXECUTED", "FAILED"]
    revision: Count
    reason: Code | None = None


class SecuritySettings(Public):
    mode: Literal["NORMAL", "ELEVATED", "LOCKDOWN"]
    dual: StrictBool


class Event(Public):
    id: UUID
    sequence: Count
    revision: Count
    kind: Literal["ACCESS", "AUDIT", "ALERT"]
    at: AwareDatetime | None
    method: Literal["FINGERPRINT", "PIN", "REMOTE", "EXIT", "SYSTEM", "LOCAL_ADMIN", "WEB_ADMIN"]
    reason: Code
    result: Literal["GRANTED", "DENIED", "PENDING", "ERROR", "APPLIED", "OPEN", "RESOLVED"]
    user: UUID | None = None
    slot: int | None = Field(default=None, ge=1, le=65535)
    approvers: list[UUID] = Field(default_factory=list, max_length=2)
    command_id: UUID | None = None
    score: Count | None = None
    evidence: list[UUID] = Field(default_factory=list, max_length=20)
    old: OperatingSettings | SecuritySettings | None = None
    new: OperatingSettings | SecuritySettings | None = None


class PendingApproval(Public):
    user: UUID
    seconds: int = Field(ge=0, le=60)


class State(Public):
    approval: PendingApproval | None = None
    revision: Count
    people: list[User] = Field(max_length=128)
    fingerprints: list[Binding] = Field(max_length=256)
    mode: Literal["NORMAL", "ELEVATED", "LOCKDOWN"]
    dual: StrictBool
    operating: OperatingSettings
    loss: Count
    queued: Count
    cooldown: int = Field(ge=0, le=300)
    receipts: list[Receipt] = Field(default_factory=list, max_length=12)
    alerts: list[Code] = Field(default_factory=list, max_length=32)

    @model_validator(mode="after")
    def consistent(self):
        ids = {p.id for p in self.people}
        if (
            len(ids) != len(self.people)
            or len({p.code for p in self.people}) != len(ids)
            or len({f.slot for f in self.fingerprints}) != len(self.fingerprints)
            or any(f.userId not in ids for f in self.fingerprints)
        ):
            raise ValueError("Inconsistent device snapshot")
        return self


def ingest(db, device, packet, now):
    state = packet.edge
    old = device.edge_snapshot
    if old and state.revision < old["revision"]:
        raise ValueError("Stale device revision")
    body = state.model_dump(mode="json")
    if (
        old
        and old["revision"] == state.revision
        and any(old[k] != body[k] for k in ("people", "fingerprints", "mode", "dual", "operating"))
    ):
        raise ValueError("Conflicting device revision")
    device.edge_snapshot = body
    device.applied_policy_version = state.revision
    device.position, device.sensor_at = packet.position, now
    device.open_alarm_at = None
    for result in state.receipts:
        cmd = db.get(DeviceCommand, result.id)
        if (
            not cmd
            or cmd.kind != "EDGE"
            or cmd.device_id != device.id
            or result.revision > state.revision
            or cmd.status in ("EXECUTED", "FAILED", "DENIED")
            or cmd.status == result.status
        ):
            continue
        if result.status == "ACCEPTED" and (cmd.status != "PENDING" or now >= cmd.expires_at):
            continue
        if result.status == "EXECUTED" and result.revision < cmd.expected_revision + int(
            cmd.edge_action != "REMOTE_UNLOCK"
        ):
            continue
        cmd.status, cmd.reason = result.status, result.reason
        if result.status != "ACCEPTED":
            cmd.completed_at = now
            action = "REMOTE_UNLOCK_BY_ADMIN" if cmd.edge_action == "REMOTE_UNLOCK" else cmd.edge_action
            db.add(
                AuditLog(
                    admin_id=cmd.admin_id,
                    action=action + "_" + result.status,
                    target=f"{device.id}/{cmd.id}",
                    details={"revision": result.revision},
                )
            )
    ids = []
    for item in packet.journal:
        value = item.model_dump(mode="json", exclude_none=True)
        existing = db.get(EdgeEvent, (device.id, item.id))
        if existing and existing.body != value:
            raise ValueError("Conflicting event ID")
        if not existing:
            db.add(
                EdgeEvent(
                    device_id=device.id,
                    event_id=item.id,
                    sequence=item.sequence,
                    kind=item.kind,
                    at=item.at,
                    body=value,
                )
            )
            db.flush()
        ids.append(str(item.id))
    return ids


def events(db, device, actor="", result=None, day=None, limit=100, offset=0):
    from datetime import datetime, time
    from zoneinfo import ZoneInfo

    LOCAL_ZONE = ZoneInfo("Asia/Ho_Chi_Minh")

    users = {u["id"]: u["name"] or u["code"] for u in device.edge_snapshot["people"]}
    q = select(EdgeEvent).where(EdgeEvent.device_id == device.id, EdgeEvent.kind == "ACCESS")
    if result:
        q = q.where(EdgeEvent.body["result"].astext == result)
    if actor:
        names = [k for k, v in users.items() if actor.casefold() in v.casefold()]
        q = q.where(
            EdgeEvent.body["user"].astext.in_(names)
            | ((EdgeEvent.body["user"].astext.is_(None)) & (actor.casefold() in "chưa xác định"))
        )
    if day:
        start = datetime.combine(day, time.min, LOCAL_ZONE)
        q = q.where(EdgeEvent.at >= start, EdgeEvent.at < start + timedelta(days=1))
    return [
        {
            "id": row.event_id,
            "at": row.at,
            "doorId": device.door_id,
            "actor": users.get(row.body.get("user"), "Chưa xác định"),
            **row.body,
            "timeQuality": "UTC" if row.at else "UNKNOWN",
            "approverIds": row.body.get("approvers", []),
        }
        for row in db.scalars(q.order_by(EdgeEvent.sequence.desc()).limit(limit).offset(offset))
    ]


def projection(db, device, door, online):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from sqlalchemy import func

    LOCAL_ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
    from app.mqtt.commands import command_payload

    state = device.edge_snapshot
    changes = db.scalars(
        select(DeviceCommand)
        .where(DeviceCommand.device_id == device.id, DeviceCommand.kind == "EDGE")
        .order_by(DeviceCommand.at.desc())
        .limit(32)
    )
    latest = {}
    for change in changes:
        key = {"ENROLL": "enrollment", "DELETE_PRINT": "deletion", "REMOTE_UNLOCK": "command"}.get(
            change.edge_action, "change"
        )
        latest.setdefault(key, command_payload(change))
    rows = db.scalars(
        select(EdgeEvent)
        .where(EdgeEvent.device_id == device.id, EdgeEvent.kind == "AUDIT")
        .order_by(EdgeEvent.sequence.desc())
        .limit(100)
    )
    start = datetime.now(LOCAL_ZONE).replace(hour=0, minute=0, second=0, microsecond=0)
    outcome = EdgeEvent.body["result"].astext
    counts = dict(
        db.execute(
            select(outcome, func.count())
            .where(
                EdgeEvent.device_id == device.id,
                EdgeEvent.kind == "ACCESS",
                EdgeEvent.at >= start,
                EdgeEvent.at < start + timedelta(days=1),
            )
            .group_by(outcome)
        ).all()
    )
    alert_rows = list(
        db.scalars(
            select(EdgeEvent)
            .where(EdgeEvent.device_id == device.id, EdgeEvent.kind == "ALERT")
            .order_by(EdgeEvent.sequence.desc())
            .limit(100)
        )
    )
    codes = dict.fromkeys([*state["alerts"], *(row.body["reason"] for row in alert_rows)])
    alerts = []
    latest_risk = None
    weights = {
        "UNKNOWN_FINGERPRINT": 1,
        "INVALID_PIN": 1,
        "USER_DISABLED": 2,
        "DOOR_LEFT_OPEN": 3,
        "REMOTE_UNLOCK_BY_ADMIN": 1,
    }
    for code in codes:
        opened = next(
            (r for r in alert_rows if r.body["reason"] == code and r.body["result"] == "OPEN"), None
        )
        evidence = []
        for identifier in opened.body.get("evidence", []) if opened else []:
            event = db.get(EdgeEvent, (device.id, UUID(identifier)))
            reason = event.body["reason"] if event else "EVENT_UNAVAILABLE"
            evidence.append(
                {
                    "eventId": identifier,
                    "reason": reason,
                    "weight": weights.get(reason, 0),
                    "at": event.at if event else None,
                }
            )
        alerts.append(
            {
                "id": code,
                "reason": code,
                "title": code,
                "resolved": code not in state["alerts"],
                "at": opened.at if opened else None,
                "evidence": evidence,
            }
        )
        if (
            opened
            and code in ("RISK_HIGH", "RISK_MEDIUM")
            and (latest_risk is None or opened.sequence > latest_risk["sequence"])
        ):
            latest_risk = {
                "at": opened.at,
                "score": opened.body["score"],
                "level": code.removeprefix("RISK_"),
                "evidence": evidence,
                "sequence": opened.sequence,
            }
    pending = state.get("approval")
    web_audit = db.scalars(
        select(AuditLog)
        .where(AuditLog.target.startswith(device.id + "/", autoescape=True))
        .order_by(AuditLog.at.desc())
        .limit(100)
    )
    return {
        "localFirst": True,
        "door": {
            "id": door.id,
            "name": door.name,
            "location": door.location,
            "deviceId": device.id,
            "position": device.position,
            "actuator": device.actuator,
            "online": online,
            "lastSeen": device.last_seen,
            "firmware": device.firmware,
            "virtual": device.firmware.startswith("python-sim/"),
            "sensorOk": device.sensor_ok,
            "actuatorOk": device.actuator_ok,
            "mode": state["mode"],
            "dual": state["dual"],
            "policyVersion": state["revision"],
            "cooldownUntil": device.heartbeat_at + timedelta(seconds=state["cooldown"])
            if state["cooldown"]
            else None,
        },
        "people": [{**u, "name": u["name"] or u["code"]} for u in state["people"]],
        "fingerprints": [{**f, "deviceId": device.id} for f in state["fingerprints"]],
        "operating": {"settings": state["operating"], "revision": state["revision"], "applied": True},
        "historyLoss": state["loss"],
        "unsynced": state["queued"],
        "events": events(db, device),
        "today": {
            "total": sum(counts.values()),
            "granted": counts.get("GRANTED", 0),
            "denied": counts.get("DENIED", 0),
        },
        "alerts": alerts,
        "risk": latest_risk,
        "approval": {
            "userId": pending["user"],
            "expiry": int(device.heartbeat_at.timestamp() * 1000) + pending["seconds"] * 1000,
        }
        if pending and online
        else None,
        "audit": [
            {
                "id": r.event_id,
                "at": r.at,
                "action": r.body["reason"],
                "target": r.body.get("user") or device.id,
                "actor": r.body["method"],
                "details": r.body,
            }
            for r in rows
        ]
        + [
            {
                "id": a.id,
                "at": a.at,
                "action": a.action,
                "target": a.target,
                "actor": str(a.admin_id) if a.admin_id else "SYSTEM",
                "details": a.details,
            }
            for a in web_audit
        ],
        **latest,
    }
