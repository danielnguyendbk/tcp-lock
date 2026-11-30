from os import environ

from sqlalchemy.orm import Session

from app.core.database import database_url, engine
from app.models.policy import DoorSecurity
from app.models.schema import Device, Door

DEVICE = "SIM-WOKWI"
DOOR = "DOOR-WOKWI"


def require_wokwi():
    url = database_url()
    if (
        url.host != "127.0.0.1"
        or url.port != 55436
        or url.database != "tcp_lock_wokwi"
        or environ.get("TCP_LOCK_MQTT_PORT") != "18886"
        or environ.get("TCP_LOCK_MQTT_DEVICE_ID") != DEVICE
    ):
        raise RuntimeError("Load mqtt-env.ps1 -Wokwi to use the dedicated Wokwi environment.")


def configure():
    require_wokwi()
    with Session(engine()) as db, db.begin():
        if not db.get(Door, DOOR):
            db.add(Door(id=DOOR, name="Cửa Wokwi", location="Phòng mô phỏng ESP32"))
            db.flush()
        device = db.get(Device, DEVICE)
        if device is None:
            db.add(Device(id=DEVICE, door_id=DOOR))
        elif device.door_id != DOOR:
            raise RuntimeError("Existing Wokwi device is registered for a different door.")
        if not db.get(DoorSecurity, DOOR):
            db.add(DoorSecurity(door_id=DOOR))


if __name__ == "__main__":
    configure()
    print("Wokwi device registry ready.")
