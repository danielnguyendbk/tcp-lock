"""Run Chrome against a fresh test DB, real MQTT TLS and a temporary simulator.

Start an isolated Compose test stack first. This runner refuses to replace an
existing SIM-TEST device; it never deletes existing rows or touches hardware.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from secrets import randbelow, token_urlsafe
from threading import Event, Thread
from urllib.parse import quote
from uuid import uuid4

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root / "tcp-lock-Backend"), str(root / "tcp-lock-Simulator/src")]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--tls-dir", type=Path, required=True, help="Directory with server.crt/server.key")
parser.add_argument("--mqtt-port", default="18889")
parser.add_argument("--artifacts", type=Path)
args = parser.parse_args()
tls = args.tls_dir.resolve()
if not all((tls / name).is_file() for name in ("server.crt", "server.key")):
    parser.error("TLS certificate/key missing")
values = {}
for line in (root / ".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
env = os.environ
database = (
    "postgresql+psycopg://tcp_lock:"
    + quote(values["TCP_LOCK_DB_PASSWORD"], safe="")
    + "@127.0.0.1:55434/tcp_lock_test"
)
env.update(
    APP_ENV="test",
    DATABASE_URL=database,
    TEST_DATABASE_URL=database,
    TCP_LOCK_MQTT_ENABLED="1",
    TCP_LOCK_MQTT_DEVICE_ID="SIM-TEST",
    TCP_LOCK_MQTT_HOST="127.0.0.1",
    TCP_LOCK_MQTT_PORT=args.mqtt_port,
    TCP_LOCK_MQTT_CA_FILE=str(tls / "server.crt"),
    TCP_LOCK_WEB_CERT=str(tls / "server.crt"),
    TCP_LOCK_WEB_KEY=str(tls / "server.key"),
    TCP_LOCK_DOOR_ID="UI-" + uuid4().hex[:12],
    TCP_LOCK_ADMIN_USERNAME="ui-" + uuid4().hex[:12],
    TCP_LOCK_ADMIN_PASSWORD=token_urlsafe(24),
)
for key in ("BACKEND_PASSWORD", "DEVICE_PASSWORD", "POLICY_KEY"):
    env["TCP_LOCK_MQTT_" + key] = values["TCP_LOCK_TEST_MQTT_" + key]
if args.artifacts:
    args.artifacts.mkdir(parents=True, exist_ok=True)
    env["TCP_LOCK_BROWSER_ARTIFACT_DIR"] = str(args.artifacts.resolve())

# Imports after configuring the dedicated test environment.
from alembic import command
from alembic.config import Config
from app.api.auth import passwords
from app.core.database import engine
from app.models.schema import Admin, Device, Door
from sqlalchemy.orm import Session
from tcp_lock_sim.device import Simulator

config = Config(str(root / "tcp-lock-Backend/alembic.ini"))
config.set_main_option("script_location", str(root / "tcp-lock-Backend/alembic"))
command.upgrade(config, "head")
with Session(engine()) as db, db.begin():
    if db.get(Device, "SIM-TEST"):
        raise SystemExit("SIM-TEST already exists. Use a fresh isolated Compose test stack; data preserved.")
    db.add(Door(id=env["TCP_LOCK_DOOR_ID"], name="Cửa kiểm thử", location="Lab"))
    db.flush()
    db.add(Device(id="SIM-TEST", door_id=env["TCP_LOCK_DOOR_ID"]))
    db.add(Admin(username=env["TCP_LOCK_ADMIN_USERNAME"], password_hash=passwords.hash(env["TCP_LOCK_ADMIN_PASSWORD"])))

with tempfile.TemporaryDirectory(prefix="tcp-lock-web-test-") as directory:
    folder = Path(directory)
    env["TCP_LOCK_SIM_CONTROL_DIR"] = directory
    sim = Simulator(folder / "device.sqlite", heartbeat=0.3)
    admin_pin = f"{randbelow(1000000):06d}"
    unlock_pin = f"{(int(admin_pin) + 1) % 1000000:06d}"
    stop = Event()

    def control():
        while not stop.wait(0.05):
            request = folder / "request.json"
            if not request.exists():
                continue
            data = json.loads(request.read_text())
            request.unlink()
            if type(data.get("ignore")) is not bool:
                continue
            with sim.lock:
                sim.ignore_commands = data["ignore"]
            pending = folder / "response.tmp"
            pending.write_text(json.dumps({"id": data["id"]}))
            pending.replace(folder / "response.json")

    thread = Thread(target=control, daemon=True)
    try:
        sim.setup(admin_pin, unlock_pin)
        sim.admin(admin_pin)
        sim.manage("PAIR", {"enable": True})
        sim.start()
        thread.start()
        result = subprocess.run(["npm", "run", "test:ui:api"], cwd=root / "tcp-lock-Frontend", check=False)
    finally:
        stop.set()
        if thread.is_alive():
            thread.join(timeout=2)
        sim.close()
sys.exit(result.returncode)
