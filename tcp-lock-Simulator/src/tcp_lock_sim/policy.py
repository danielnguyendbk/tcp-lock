import json
from datetime import UTC, datetime

DEFAULT_OPERATING = dict(
    door_open_alarm_seconds=300,
    failed_scan_lockout_threshold=5,
    failed_scan_cooldown_seconds=15,
    relock_if_not_open_seconds=5,
    dual_approval_window_seconds=30,
)


def valid_operating(value):
    if not isinstance(value, dict) or set(value) != set(DEFAULT_OPERATING):
        return False
    for name, minimum, maximum, step in [
        ("door_open_alarm_seconds", 300, 3600, 60),
        ("failed_scan_cooldown_seconds", 15, 300, 15),
        ("relock_if_not_open_seconds", 5, 15, 1),
        ("dual_approval_window_seconds", 30, 60, 5),
    ]:
        n = value[name]
        if type(n) is not int or not minimum <= n <= maximum or n % step:
            return False
    n = value["failed_scan_lockout_threshold"]
    return n is None or (type(n) is int and n in (5, 10, 15, 20))


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def instant(value):
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Timestamp must include a timezone")
    return parsed.astimezone(UTC)
