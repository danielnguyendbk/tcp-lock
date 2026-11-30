from pathlib import Path
from secrets import token_urlsafe

keys = (
    "TCP_LOCK_MQTT_BACKEND_PASSWORD",
    "TCP_LOCK_MQTT_DEVICE_PASSWORD",
    "TCP_LOCK_MQTT_POLICY_KEY",
    "TCP_LOCK_TEST_MQTT_BACKEND_PASSWORD",
    "TCP_LOCK_TEST_MQTT_DEVICE_PASSWORD",
    "TCP_LOCK_TEST_MQTT_POLICY_KEY",
    "TCP_LOCK_WOKWI_MQTT_BACKEND_PASSWORD",
    "TCP_LOCK_WOKWI_MQTT_DEVICE_PASSWORD",
    "TCP_LOCK_WOKWI_MQTT_POLICY_KEY",
    "TCP_LOCK_WOKWI_ADMIN_PASSWORD",
)
path = Path(__file__).resolve().parents[2] / ".env"
entries = {
    key: value.strip()
    for line in path.read_text(encoding="utf-8-sig").splitlines()
    if not line.lstrip().startswith("#") and "=" in line
    for key, value in [line.split("=", 1)]
}
if any(key in entries and (len(entries[key]) < 24 or entries[key].startswith("CHANGE_ME")) for key in keys):
    raise SystemExit("Replace existing placeholder or short MQTT values in .env before starting.")
missing = [key for key in keys if key not in entries]
if missing:
    with path.open("a", encoding="utf-8") as config:
        config.write("\n# MQTT credentials generated for local development and tests\n")
        config.writelines(f"{key}={token_urlsafe(32)}\n" for key in missing)
    print(f"Created {len(missing)} local credentials in the local .env.")
else:
    print("Kept the existing local credentials.")
