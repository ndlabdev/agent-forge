from datetime import datetime, timedelta, timezone

from croniter import CroniterBadCronError, CroniterBadDateError, croniter
from typing import Literal

from pydantic import BaseModel, Field, field_validator

_MIN_INTERVAL_SECONDS = 300  # 5 minutes
# Gaps are checked over every run in this window from the start of today
# (every pattern of a day, a week, and the first day it fires at all)...
_CHECK_WINDOW = timedelta(days=8)
# ...or this many runs, whichever comes first (every 5 minutes for 8 days is 2,304).
_CHECK_MAX_RUNS = 3000


def _check_cron_interval(expr: str) -> None:
    """Reject cron expressions that ever fire twice within 5 minutes — any two
    runs, not just the next two (`0,1 * * * *` runs at :00 and :01)."""
    if not croniter.is_valid(expr):
        raise ValueError("Invalid cron expression")
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        it = croniter(expr, today - timedelta(seconds=1))
        prev = it.get_next(datetime)
        end = prev + _CHECK_WINDOW
        for _ in range(_CHECK_MAX_RUNS):
            nxt = it.get_next(datetime)
            if (nxt - prev).total_seconds() < _MIN_INTERVAL_SECONDS:
                raise ValueError(
                    f"Cron interval too frequent. Minimum interval is {_MIN_INTERVAL_SECONDS // 60} minutes.")
            if nxt > end:
                break
            prev = nxt
    except (CroniterBadDateError, CroniterBadCronError):
        raise ValueError("This cron expression never runs") from None


def _clean_name(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


class ScheduleCreate(BaseModel):
    cron_expression: str = Field(min_length=1, max_length=100)
    task_description: str = Field(min_length=1, max_length=10000)
    timezone: str = Field(default="UTC", max_length=50)
    name: str | None = Field(default=None, max_length=100)
    # Besides the run page: email the result to you (every time, or when it fails).
    deliver: Literal["in_app", "email"] = "in_app"
    deliver_on: Literal["always", "failure"] = "always"

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str | None) -> str | None:
        return _clean_name(v)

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
    name: str | None = Field(default=None, max_length=100)
    deliver: Literal["in_app", "email"] | None = None
    deliver_on: Literal["always", "failure"] | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str | None) -> str | None:
        return _clean_name(v)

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


class SchedulePreview(ScheduleCreate):
    """What a schedule would do: its next times, and its task as its next run
    gets it (for an existing schedule, schedule_id fills {{last_run_date}})."""
    task_description: str = Field(default="", max_length=10000)
    schedule_id: str | None = Field(default=None, max_length=36)


class ScheduleActive(BaseModel):
    """Pause (false) or resume (true). Without it, the toggle flips (older clients)."""
    is_active: bool | None = None


class ScheduleOut(BaseModel):
    id: str
    agent_id: str
    user_id: str | None = None
    name: str | None = None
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
    # How its latest run ended, and failed runs in a row (5 pause it).
    last_run_id: str | None = None
    last_status: str | None = None
    consecutive_failures: int = 0
    # Paused by the system: failures | access_lost, and why.
    paused_reason: str | None = None
    paused_detail: str | None = None
    # Times it came due and didn't run, the latest and why.
    skipped_count: int = 0
    last_skipped_at: datetime | None = None
    last_skip_reason: str | None = None
    deliver: str = "in_app"
    deliver_on: str = "always"
    # Someone else's (an organization's owner sees members' schedules): who.
    owner_name: str | None = None

    model_config = {"from_attributes": True}
