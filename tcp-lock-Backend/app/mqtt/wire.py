from datetime import UTC, datetime
from hashlib import sha256
from hmac import new
from json import dumps
from os import environ
from typing import Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, Field, StrictBool

from app.services.edge import Event, State

PREFIX = "iot/v1/devices"
MAX_PACKET = 65536
MAX_SLOT = 65535


def canonical(value: dict) -> bytes:
    return dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def signed(value: dict, key: bytes) -> dict:
    return {**value, "signature": new(key, canonical(value), sha256).hexdigest()}


def utc_now() -> datetime:
    return datetime.now(UTC)


def envelope(device_id: str, connection_id: UUID, **payload) -> dict:
    return {
        "schema_version": 1,
        "device_id": device_id,
        "connection_id": str(connection_id),
        "timestamp": utc_now().isoformat(),
        **payload,
    }


def stale_after() -> int:
    threshold = int(environ.get("TCP_LOCK_HEARTBEAT_TTL", "30"))
    if not 2 <= threshold <= 120:
        raise ValueError("Heartbeat TTL must be between 2 and 120 seconds")
    return threshold


class WireMessage(BaseModel):
    schema_version: int = Field(strict=True, ge=1, le=1)
    device_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    connection_id: UUID
    timestamp: AwareDatetime


class Heartbeat(WireMessage):
    edge: State | None = None
    journal: list[Event] = Field(default_factory=list, max_length=20)
    event_id: UUID
    firmware: str = Field(min_length=1, max_length=64)
    sensor_ok: StrictBool
    actuator_ok: StrictBool
    position: Literal["OPEN", "CLOSED"]
    actuator: Literal["LOCKED", "UNLOCKED"] | None


def client_id() -> str:
    return "tcp-lock-" + uuid4().hex[:16]
