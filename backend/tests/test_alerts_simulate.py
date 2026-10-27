"""A rule replayed on past runs (core/alerts.simulate) — the preview of a new
rule (docs/ALERTS_PLAN.md A9)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.alerts import _Run, simulate

T0 = datetime(2026, 10, 1, tzinfo=timezone.utc)


def _run(agent: str, status: str, minutes: int, **kw) -> _Run:
    at = T0 + timedelta(minutes=minutes)
    return _Run(agent, status, at, at, kw.get("duration_ms"), kw.get("credits", 0), kw.get("cost", 0))


def _sim(runs, **rule):
    spec = {"operator": "gte", "window_minutes": 60, "min_runs": 5, "start": T0, "end": T0 + timedelta(days=2), **rule}
    return simulate(runs, **spec)


def test_a_streak_begins_with_the_run_that_makes_it_long_enough_and_ends_with_a_success():
    runs = [_run("a", "error", 10), _run("a", "error", 20), _run("a", "cancelled", 25), _run("a", "timeout", 30),
            _run("a", "success", 40), _run("a", "error", 50)]
    [inc] = _sim(runs, metric="consecutive_failures", threshold=3)["a"]
    assert inc == [T0 + timedelta(minutes=30), T0 + timedelta(minutes=40)]


def test_a_streak_still_going_is_open():
    found = _sim([_run("b", "error", m) for m in (1, 2, 3, 4)], metric="consecutive_failures", threshold=3)
    assert found["b"] == [[T0 + timedelta(minutes=3), None]]


def test_an_error_rate_holds_only_over_its_minimum_of_runs_and_ends_when_the_window_moves_on():
    few = [_run("a", "error", 5), _run("a", "error", 6)]
    assert _sim(few, metric="error_rate", operator="gt", threshold=20) == {}
    many = few + [_run("a", "success", m) for m in (7, 8, 9)]
    [[began, ended]] = _sim(many, metric="error_rate", operator="gt", threshold=20)["a"]
    assert began == T0 + timedelta(minutes=30) and ended == T0 + timedelta(minutes=90)


def test_an_agent_with_no_runs_at_all_stops_running_from_the_start():
    found = _sim([], metric="run_count", operator="lt", threshold=1, window_minutes=120, agent_ids=["idle"])
    assert found["idle"] == [[T0, None]]


def test_spending_is_over_a_day_whatever_the_window():
    runs = [_run("a", "success", m, credits=30) for m in (0, 60, 120, 180)]
    found = _sim(runs, metric="credits_per_day", operator="gt", threshold=100, window_minutes=5)
    [[began, ended]] = found["a"]
    assert began == T0 + timedelta(minutes=180) and ended == T0 + timedelta(days=1)  # the first run left the day


def test_why_runs_failed_is_told_only_for_a_rule_about_failures():
    from app.core.alerts import detail
    ctx = {"reasons": [{"code": "step_limit", "count": 1}], "failed": 2, "schedules_on": 1}
    assert "Most often" in detail(ctx, "consecutive_failures") and "Most often" in detail(ctx, "error_rate")
    assert "Most often" not in detail(ctx, "run_count") and "1 schedule is still on" in detail(ctx, "run_count")
