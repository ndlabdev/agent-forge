"""Alert rules (docs/ALERTS_PLAN.md), on real Postgres: what a rule counts and
when it fires. Skipped unless TEST_PG_URL."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


async def _runs(w: World, aid: str, *specs: dict) -> list[str]:
    from app.models.run import Run
    ids = []
    async with w.factory() as db:
        for spec in specs:
            spec = dict(spec)
            run = Run(agent_id=aid, user_id=w.users[spec.pop("user", 0)].id, task="t", **spec)
            db.add(run)
            await db.flush()
            ids.append(run.id)
        await db.commit()
    return ids


def _ago(**kw: Any) -> datetime:
    return datetime.now(timezone.utc) - timedelta(**kw)


async def _value(w: World, metric: str, agent_id: str | None, owner: int = 0, **rule: Any) -> float | None:
    from app.models.alert_rule import AlertRule
    from app.workers import tasks
    r = AlertRule(user_id=w.users[owner].id, agent_id=agent_id, name="r", metric=metric, operator="gte",
                  threshold=1, window_minutes=rule.pop("window_minutes", 60), **rule)
    async with w.factory() as db:
        return await tasks._compute_metric(db, r, datetime.now(timezone.utc))


def _fail(**kw: Any) -> dict:
    return {"status": "error", "error_message": "boom", **kw}


# ── What a rule counts (AL0) ─────────────────────────────────


async def test_a_streak_is_of_the_latest_runs_not_old_ones_with_no_end_time(w):
    aid = await w.agent(0)
    # Old failures that never got an end time (rows from before it was set).
    await _runs(w, aid, *[_fail(created_at=_ago(days=100 + i)) for i in range(5)])
    await _runs(w, aid, {"status": "success", "created_at": _ago(hours=2), "completed_at": _ago(hours=2)},
                _fail(created_at=_ago(hours=1), completed_at=_ago(hours=1)))
    assert await _value(w, "consecutive_failures", aid) == 1
    await _runs(w, aid, {"status": "success", "created_at": _ago(minutes=5), "completed_at": _ago(minutes=5)})
    assert await _value(w, "consecutive_failures", aid) is None


async def test_a_stopped_run_neither_breaks_nor_extends_a_streak(w):
    aid = await w.agent(0)
    await _runs(w, aid, _fail(created_at=_ago(minutes=30), completed_at=_ago(minutes=30)),
                {"status": "cancelled", "created_at": _ago(minutes=20), "completed_at": _ago(minutes=20)},
                _fail(created_at=_ago(minutes=10), completed_at=_ago(minutes=10)))
    assert await _value(w, "consecutive_failures", aid) == 2


async def test_eval_runs_and_a_runs_steps_are_not_counted(w):
    aid, parent_agent = await w.agent(0), await w.agent(0)
    (parent,) = await _runs(w, parent_agent, {"status": "success"})
    await _runs(w, aid, *[_fail(origin="eval") for _ in range(3)], *[_fail(parent_run_id=parent) for _ in range(3)])
    assert await _value(w, "consecutive_failures", aid) is None
    assert await _value(w, "run_count", aid) == 0
    await _runs(w, aid, _fail())
    assert await _value(w, "consecutive_failures", aid) == 1


async def test_an_error_rate_needs_five_finished_runs(w):
    aid = await w.agent(0)
    await _runs(w, aid, _fail(), {"status": "running"}, {"status": "cancelled"})
    assert await _value(w, "error_rate", aid) is None
    await _runs(w, aid, _fail(), {"status": "success"}, {"status": "success"}, {"status": "timeout"})
    assert await _value(w, "error_rate", aid) == 60.0


async def test_a_manager_counts_everyones_runs_on_the_agent_a_member_only_their_own(w):
    org = await w.org(0, [1])
    aid = await w.agent(0, org_id=org)
    await w.assign(org, aid, 1)
    await _runs(w, aid, *[_fail(user=1) for _ in range(3)])
    assert await _value(w, "consecutive_failures", aid, owner=0) == 3
    assert await _value(w, "consecutive_failures", aid, owner=1) == 3
    await _runs(w, aid, *[_fail(user=0) for _ in range(2)])
    assert await _value(w, "consecutive_failures", aid, owner=0) == 5
    assert await _value(w, "consecutive_failures", aid, owner=1) == 3
