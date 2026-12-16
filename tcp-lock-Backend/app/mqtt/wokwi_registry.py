import argparse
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


def configure(hardware: bool = False):
    require_wokwi()
    # Use the dedicated demo database but keep physical bindings away from SIM-WOKWI.
    device_id, door_id = ("ESP32-AS608", "DOOR-HW") if hardware else (DEVICE, DOOR)
    with Session(engine()) as db, db.begin():
        if not db.get(Door, door_id):
            db.add(Door(
                id=door_id,
                name="Bàn thử AS608" if hardware else "Cửa Wokwi",
                location="ESP32 DevKit V1" if hardware else "Phòng mô phỏng ESP32",
            ))
            db.flush()
        device = db.get(Device, device_id)
        if device is None:
            db.add(Device(id=device_id, door_id=door_id))
        elif device.door_id != door_id:
            raise RuntimeError("Existing device is registered for a different door.")
        if not db.get(DoorSecurity, door_id):
            db.add(DoorSecurity(door_id=door_id))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--hardware", action="store_true")
    args = parser.parse_args()
    configure(args.hardware)
    print("Hardware device registry ready." if args.hardware else "Wokwi device registry ready.")
