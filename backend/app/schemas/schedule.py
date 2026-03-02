from datetime import datetime

from croniter import croniter
from pydantic import BaseModel, Field, field_validator


class ScheduleCreate(BaseModel):
    cron_expression: str = Field(min_length=1, max_length=100)
    task_description: str = Field(min_length=1, max_length=10000)
    timezone: str = Field(default="UTC", max_length=50)

    @field_validator("cron_expression")
    @classmethod
    def validate_cron(cls, v: str) -> str:
        if not croniter.is_valid(v):
            raise ValueError("Invalid cron expression")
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
        if v is not None and not croniter.is_valid(v):
            raise ValueError("Invalid cron expression")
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


class ScheduleOut(BaseModel):
    id: str
    agent_id: str
    cron_expression: str
    task_description: str
    timezone: str
    is_active: bool
    next_run_at: datetime | None
    last_run_at: datetime | None
    total_runs: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
