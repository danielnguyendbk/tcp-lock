from base64 import b64decode, b64encode
from hashlib import pbkdf2_hmac
from hmac import compare_digest
from json import dumps, loads
from pathlib import Path
from re import fullmatch
from secrets import token_bytes, token_urlsafe
from tempfile import NamedTemporaryFile

DEVICE_ID = "ESP32-001"
PREFIX = "TCP_LOCK_HARDWARE_"
KEYS = (
    "DB_PASSWORD",
    "MQTT_BACKEND_PASSWORD",
    "MQTT_DEVICE_PASSWORD",
    "MQTT_POLICY_KEY",
    "ADMIN_PASSWORD",
)
UPLINK = (
    "heartbeat",
    "access/request",
    "door/state",
    "command/ack",
    "policy/ack",
    "events/sync",
    "clock/request",
)
DOWNLINK = ("access/response", "command", "policy/sync", "events/ack", "clock/response", "enrollment/ack")
# Mosquitto Dynamic Security 2.0.22 uses a 12-byte salt and a 64-byte PBKDF2-SHA512 hash.
ITERATIONS = 120_000


def load_env(path):
    entries = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith(PREFIX) and key in entries:
            raise SystemExit(f"Duplicate hardware key: {key}. Resolve it before provisioning.")
        entries[key] = value.strip()
    return entries


def client_record(username, role, secret, previous):
    prior = next((item for item in previous if item.get("username") == username), {})
    try:
        salt = b64decode(prior["salt"], validate=True)
        prior_hash = b64decode(prior["password"], validate=True)
    except (KeyError, ValueError, TypeError):
        salt, prior_hash = b"", b""
    if len(salt) == 12 and prior.get("iterations") == ITERATIONS:
        hashed = pbkdf2_hmac("sha512", secret.encode(), salt, ITERATIONS)
    else:
        hashed = b""
    if not hashed or not compare_digest(hashed, prior_hash):
        salt = token_bytes(12)
        hashed = pbkdf2_hmac("sha512", secret.encode(), salt, ITERATIONS)
    return {
        "username": username,
        "roles": [{"rolename": role, "priority": 0}],
        "salt": b64encode(salt).decode("ascii"),
        "password": b64encode(hashed).decode("ascii"),
        "iterations": ITERATIONS,
    }


def role(rolename, outgoing, incoming):
    acls = [
        {"acltype": kind, "topic": f"iot/v1/devices/{DEVICE_ID}/{topic}", "allow": True, "priority": 0}
        for kind, topics in (
            ("publishClientSend", outgoing),
            ("publishClientReceive", incoming),
            ("subscribeLiteral", incoming),
        )
        for topic in topics
    ]
    return {"rolename": rolename, "acls": acls}


def write_acl(path, secrets):
    previous = loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    config = {
        "defaultACLAccess": {
            "publishClientSend": False,
            "publishClientReceive": False,
            "subscribe": False,
            "unsubscribe": True,
        },
        "clients": [
            client_record(
                "backend", "hardware-backend", secrets["MQTT_BACKEND_PASSWORD"], previous.get("clients", [])
            ),
            client_record(
                DEVICE_ID, "hardware-device", secrets["MQTT_DEVICE_PASSWORD"], previous.get("clients", [])
            ),
        ],
        "roles": [role("hardware-backend", DOWNLINK, UPLINK), role("hardware-device", UPLINK, DOWNLINK)],
    }
    if config == previous:
        return
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=".env.", delete=False
    ) as temp:
        temp.write(dumps(config, indent=2) + "\n")
    temporary = Path(temp.name)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    root = Path(__file__).resolve().parents[2]
    env = root / ".env"
    if not env.is_file():
        raise SystemExit("Create .env from .env.example and configure local credentials first.")
    entries = load_env(env)
    missing = {key: token_urlsafe(32) for key in KEYS if PREFIX + key not in entries}
    secrets = {key: entries[PREFIX + key] if PREFIX + key in entries else missing[key] for key in KEYS}
    existing_secrets = {
        value
        for key, value in entries.items()
        if not key.startswith(PREFIX) and key.endswith(("_PASSWORD", "_KEY"))
    }
    if any(
        not fullmatch(r"[A-Za-z0-9_-]{24,128}", value) or value.startswith("CHANGE_ME")
        for value in secrets.values()
    ):
        raise SystemExit("Hardware credentials must be random URL-safe values of 24–128 characters.")
    if len(set(secrets.values())) != len(KEYS) or set(secrets.values()) & existing_secrets:
        raise SystemExit("Hardware credentials must be distinct and must not reuse local/test credentials.")
    if missing:
        with env.open("a", encoding="utf-8", newline="\n") as config:
            config.write("\n# Hardware profile credentials\n")
            config.writelines(f"{PREFIX}{key}={value}\n" for key, value in missing.items())
    write_acl(root / ".env.hardware-mqtt.json", secrets)
    print(f"Hardware ACL ready. Added {len(missing)} missing values to .env.")


if __name__ == "__main__":
    main()
