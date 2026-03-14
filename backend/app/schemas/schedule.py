from datetime import datetime

from croniter import croniter
from pydantic import BaseModel, Field, field_validator

_MIN_INTERVAL_SECONDS = 300  # 5 minutes


def _check_cron_interval(expr: str) -> None:
    """Reject cron expressions that fire more often than every 5 minutes."""
    if not croniter.is_valid(expr):
        raise ValueError("Invalid cron expression")
    it = croniter(expr)
    first = it.get_next(datetime)
    second = it.get_next(datetime)
    if (second - first).total_seconds() < _MIN_INTERVAL_SECONDS:
        raise ValueError(
            f"Cron interval too frequent. Minimum interval is {_MIN_INTERVAL_SECONDS // 60} minutes."
        )


class ScheduleCreate(BaseModel):
    cron_expression: str = Field(min_length=1, max_length=100)
    task_description: str = Field(min_length=1, max_length=10000)
    timezone: str = Field(default="UTC", max_length=50)

    @field_validator("cron_expression")
    @classmethod
    def validate_cron(cls, v: str) -> str:
        _check_cron_interval(v)
        return v

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        import zoneinfo
        try:
            zoneinfo.ZoneInfo(v)
        except (KeyError, zoneinfo.ZoneInfoNotFoundError):
            raise ValueError(f"Invalid timezone: {v}")
        return v


class ScheduleUpdate(BaseModel):
    cron_expression: str | None = Field(default=None, min_length=1, max_length=100)
    task_description: str | None = Field(default=None, min_length=1, max_length=10000)
    timezone: str | None = Field(default=None, max_length=50)

    @field_validator("cron_expression")
    @classmethod
    def validate_cron(cls, v: str | None) -> str | None:
        if v is not None:
            _check_cron_interval(v)
        return v

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str | None) -> str | None:
        if v is None:
            return v
        import zoneinfo
        try:
            zoneinfo.ZoneInfo(v)
        except (KeyError, zoneinfo.ZoneInfoNotFoundError):
            raise ValueError(f"Invalid timezone: {v}")
        return v


class ScheduleReorder(BaseModel):
    schedule_ids: list[str] = Field(min_length=1, max_length=5)

    @field_validator("schedule_ids")
    @classmethod
    def validate_ids(cls, v: list[str]) -> list[str]:
        if len(v) != len(set(v)):
            raise ValueError("Duplicate schedule IDs not allowed")
        for sid in v:
            if not (1 <= len(sid) <= 36):
                raise ValueError("Invalid schedule ID format")
        return v


class ScheduleOut(BaseModel):
    id: str
    agent_id: str
    cron_expression: str
    task_description: str
    timezone: str
    is_active: bool
    position: int
    next_run_at: datetime | None
    last_run_at: datetime | None
    total_runs: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
