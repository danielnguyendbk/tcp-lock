"""Run the local PostgreSQL/MQTT test contract without printing credentials."""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument("--tls-ca", type=Path)
parser.add_argument("--mqtt-port", default="18885")
parser.add_argument("pytest_args", nargs="*")
args = parser.parse_args()
values = {}
for line in (root / ".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
env = dict(os.environ)
env.update(
    APP_ENV="test",
    TCP_LOCK_MQTT_ENABLED="1",
    TCP_LOCK_MQTT_DEVICE_ID="SIM-TEST",
    TCP_LOCK_MQTT_HOST="127.0.0.1",
    TCP_LOCK_MQTT_PORT=args.mqtt_port,
    TEST_DATABASE_URL="postgresql+psycopg://tcp_lock:"
    + quote(values["TCP_LOCK_DB_PASSWORD"], safe="")
    + "@127.0.0.1:55434/tcp_lock_test",
)
for key in ("BACKEND_PASSWORD", "DEVICE_PASSWORD", "POLICY_KEY"):
    env["TCP_LOCK_MQTT_" + key] = values["TCP_LOCK_TEST_MQTT_" + key]
if args.tls_ca:
    env["TCP_LOCK_MQTT_CA_FILE"] = str(args.tls_ca.resolve())
else:
    env.pop("TCP_LOCK_MQTT_CA_FILE", None)
python = (
    root
    / "tcp-lock-Backend/.venv"
    / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
)
base = [str(python), "-m", "pytest", "-q", "--tb=short"]
if args.pytest_args:
    sys.exit(subprocess.run([*base, *args.pytest_args], env=env, cwd=root / "tcp-lock-Backend", check=False).returncode)
for marker, enabled in (("not mqtt", "0"), ("mqtt", "1")):
    env["TCP_LOCK_MQTT_ENABLED"] = enabled
    result = subprocess.run([*base, "-m", marker], env=env, cwd=root / "tcp-lock-Backend", check=False)
    if result.returncode:
        sys.exit(result.returncode)
