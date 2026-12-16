from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

LOCAL_ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
Mode = Literal["NORMAL", "ELEVATED", "LOCKDOWN"]
Result = Literal["GRANTED", "DENIED", "PENDING"]

RISK_WEIGHTS = {
    "UNKNOWN_FINGERPRINT": 2,
    "UNKNOWN_PIN": 2,
    "USER_DISABLED": 2,
    "NO_PERMISSION": 2,
    "OUTSIDE_SCHEDULE": 1,
    "TEMP_ACCESS_EXPIRED": 1,
    "DOOR_LEFT_OPEN": 3,
    "FACE_MISMATCH": 2,
    "FACE_MISMATCHED": 2,
    "NO_FACE": 1,
    "NO_FACE_DETECTED": 1,
    "MULTIPLE_FACES": 2,
    "FACE_NOT_ENROLLED": 1,
    "LOITERING_SUSPECTED": 2,
    "TAILGATING_SUSPECTED": 3,
}


@dataclass(frozen=True)
class PolicyRules:
    dual_window: timedelta = timedelta(seconds=30)
    decision_lifetime: timedelta = timedelta(seconds=2)
    failure_window: timedelta = timedelta(seconds=60)
    failures_to_cooldown: int = 3
    cooldown: timedelta = timedelta(seconds=30)
    door_open_timeout: timedelta = timedelta(seconds=20)
    risk_window: timedelta = timedelta(seconds=60)
    medium_risk: int = 3
    high_risk: int = 6


@dataclass(frozen=True)
class Window:
    days: Sequence[int]
    start: time
    end: time

    def matches(self, instant: datetime) -> bool:
        local = instant.astimezone(LOCAL_ZONE)
        day = (local.weekday() + 1) % 7
        return day in self.days and self.start <= local.time() < self.end


@dataclass(frozen=True)
class TemporaryWindow:
    start: datetime
    end: datetime


def identity_denial(
    *,
    active: bool,
    permission: bool | None,
    windows: Sequence[Window],
    temporary: Sequence[TemporaryWindow],
    mode: Mode,
    now: datetime,
) -> str | None:
    if not active:
        return "USER_DISABLED"
    if permission is False:
        return "NO_PERMISSION"
    if mode == "NORMAL" and any(grant.start <= now <= grant.end for grant in temporary):
        return None
    if permission and any(window.matches(now) for window in windows):
        return None
    if permission:
        return "OUTSIDE_SCHEDULE"
    if mode == "NORMAL" and any(grant.end < now for grant in temporary):
        return "TEMP_ACCESS_EXPIRED"
    return "NO_PERMISSION"


def remote_denial(mode: Mode, dual: bool, cooling_down: bool) -> str | None:
    if mode == "LOCKDOWN":
        return "LOCKDOWN_ACTIVE"
    if cooling_down:
        return "DEVICE_LOCKOUT"
    if mode == "ELEVATED" or dual:
        return "SECOND_APPROVER_REQUIRED"
    return None
