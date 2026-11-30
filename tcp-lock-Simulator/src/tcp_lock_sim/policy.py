import hashlib
import hmac
import json
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
CACHE_TTL = 120


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def instant(value):
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Timestamp must include a timezone")
    return parsed.astimezone(UTC)


def valid_signature(message, key):
    if not isinstance(message, dict) or not isinstance(message.get("signature"), str):
        return False
    body = {name: value for name, value in message.items() if name != "signature"}
    expected = hmac.new(key, canonical(body), hashlib.sha256).hexdigest()
    return hmac.compare_digest(message["signature"], expected)


def evaluate(policy, slot, now):
    if not policy["offline_allowed"] or policy["mode"] != "NORMAL" or policy["dual"]:
        return "OFFLINE_POLICY_BLOCKED", None
    when = policy["cooldown_until"]
    if when and now < instant(when):
        return "DEVICE_LOCKOUT", None
    item = policy["entries"].get(str(slot))
    if item is None:
        return "UNKNOWN_FINGERPRINT", None
    user_id = item["user_id"]
    if not item["active"]:
        return "USER_DISABLED", user_id
    if item["allow"] is False:
        return "NO_PERMISSION", user_id
    if any(instant(grant["start"]) <= now <= instant(grant["end"]) for grant in item["temporary"]):
        return "ACCESS_GRANTED", user_id
    if item["allow"] is True:
        local = now.astimezone(ZONE)
        day = (local.weekday() + 1) % 7
        if any(
            day in window["days"]
            and time.fromisoformat(window["start"]) <= local.time() < time.fromisoformat(window["end"])
            for window in item["windows"]
        ):
            return "ACCESS_GRANTED", user_id
        return "OUTSIDE_SCHEDULE", user_id
    if any(instant(grant["end"]) < now for grant in item["temporary"]):
        return "TEMP_ACCESS_EXPIRED", user_id
    return "NO_PERMISSION", user_id
