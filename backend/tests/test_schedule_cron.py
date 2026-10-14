"""A schedule may not run twice within 5 minutes — at any two of its runs,
whenever it is saved."""

from datetime import datetime, timezone

import pytest

from app.schemas import schedule as schedule_schema
from app.schemas.schedule import ScheduleCreate


def _at(monkeypatch, when: datetime) -> None:
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return when if tz is None else when.astimezone(tz)
    monkeypatch.setattr(schedule_schema, "datetime", Clock)


@pytest.mark.parametrize("saved_at", [datetime(2026, 10, 14, h, m, tzinfo=timezone.utc)
                                      for h, m in [(0, 0), (8, 30), (9, 0), (9, 59), (23, 59)]]
                         + [datetime(2026, 10, 1, 9, 0, 30, tzinfo=timezone.utc)])
@pytest.mark.parametrize("cron", ["0,1 * * * *", "0,59 * * * *", "*/1 9 * * *", "0-4 9 * * *",
                                  "0,1 9 1 * *", "58,59 23 * * *", "*/2 * * * *"])
def test_too_frequent_is_refused_whenever_it_is_saved(monkeypatch, saved_at, cron):
    _at(monkeypatch, saved_at)
    with pytest.raises(ValueError):
        ScheduleCreate(cron_expression=cron, task_description="t")


@pytest.mark.parametrize("cron", ["*/5 * * * *", "0 9 * * 1-5", "0 */6 * * *", "30 8 1 * *", "0,30 * * * *",
                                  "0 0 29 2 *", "55 23 * * *"])
def test_ordinary_schedules_are_accepted(monkeypatch, cron):
    _at(monkeypatch, datetime(2026, 10, 14, 9, 0, tzinfo=timezone.utc))
    assert ScheduleCreate(cron_expression=cron, task_description="t").cron_expression == cron


@pytest.mark.parametrize("cron", ["0 0 30 2 *", "not a cron", "61 * * * *"])
def test_a_cron_that_never_runs_or_is_not_one_is_refused(cron):
    with pytest.raises(ValueError):
        ScheduleCreate(cron_expression=cron, task_description="t")
