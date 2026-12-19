from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OperatingSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    door_open_alarm_seconds: int = Field(ge=300, le=3600, multiple_of=60)
    failed_scan_lockout_threshold: Literal[5, 10, 15, 20] | None
    failed_scan_cooldown_seconds: int = Field(ge=15, le=300, multiple_of=15)
    relock_if_not_open_seconds: int = Field(ge=5, le=15)
    dual_approval_window_seconds: int = Field(ge=30, le=60, multiple_of=5)

    @field_validator("failed_scan_lockout_threshold", mode="before")
    @classmethod
    def integer_threshold(cls, value):
        if value is not None and type(value) is not int:
            raise ValueError("Threshold must be an integer or null")
        return value


def operating_values(security):
    return {name: getattr(security, name) for name in OperatingSettings.model_fields}
