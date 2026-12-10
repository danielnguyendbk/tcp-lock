"""Provision the single hardware door without changing other environments."""

from os import environ

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.database import database_url, engine
from app.models.policy import DoorSecurity
from app.models.schema import Device, Door

DEVICE = "ESP32-001"
DOOR = "DOOR-HW-001"


def require_hardware():
    url = database_url()
    if (
        (url.host, url.port, url.database) != ("127.0.0.1", 55436, "tcp_lock_hardware")
        or environ.get("TCP_LOCK_MQTT_HOST") != "127.0.0.1"
        or environ.get("TCP_LOCK_MQTT_PORT") != "18886"
        or environ.get("TCP_LOCK_MQTT_DEVICE_ID") != DEVICE
    ):
        raise SystemExit("Load hardware-env.ps1 first. Provisioning requires the hardware DB and broker.")


def provision():
    require_hardware()
    with Session(engine()) as db, db.begin():
        db.execute(
            insert(Door)
            .values(id=DOOR, name="Cửa phần cứng", location="Phòng Lab")
            .on_conflict_do_nothing(index_elements=[Door.id])
        )
        db.execute(insert(Device).values(id=DEVICE, door_id=DOOR).on_conflict_do_nothing())
        bound_door = db.scalar(select(Device.door_id).where(Device.id == DEVICE))
        if bound_door != DOOR:
            raise SystemExit("Hardware registry conflicts with an existing device or door assignment.")
        db.execute(
            insert(DoorSecurity)
            .values(door_id=DOOR)
            .on_conflict_do_nothing(index_elements=[DoorSecurity.door_id])
        )
    print(f"Hardware registry ready: {DOOR} / {DEVICE}. Existing state preserved.")


if __name__ == "__main__":
    provision()
