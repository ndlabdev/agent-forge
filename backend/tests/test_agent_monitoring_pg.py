"""An agent's Monitoring and Alerts tabs (docs/AGENTS_UI_PLAN.md §9), on real
Postgres: Monitoring counts the runs its Overview counts and says how many
finished well; run alerts default to failures and time-outs, and one toggle
can't undo another. Skipped unless TEST_PG_URL."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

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
            run = Run(agent_id=aid, user_id=w.users[spec.pop("user", 0)].id, task="t", **spec)
            db.add(run)
            await db.flush()
            ids.append(run.id)
        await db.commit()
    return ids


async def _analytics(w: World, aid: str, period: int = 30) -> dict:
    r = await w.client.get(f"/api/v1/analytics/agents/{aid}", params={"period": period})
    assert r.status_code == 200, r.text
    return r.json()["data"]


# ── Monitoring ───────────────────────────────────────────────


async def test_monitoring_counts_its_own_runs_like_its_overview_and_evals_and_steps_apart(w):
    aid, parent_agent = await w.agent(0), await w.agent(0)
    (parent,) = await _runs(w, parent_agent, {"status": "success"})
    await _runs(w, aid,
                {"status": "success", "duration_ms": 1000},
                {"status": "success", "duration_ms": 3000},
                {"status": "error", "error_message": "boom", "duration_ms": 50_000},
                {"status": "timeout", "duration_ms": 2000},
                {"status": "cancelled", "error_message": "stopped by you", "duration_ms": 900_000},
                {"status": "running"},
                {"status": "error", "origin": "eval"},
                {"status": "success", "origin": "eval", "parent_run_id": parent},
                {"status": "success", "parent_run_id": parent})
    w.as_user(0)
    a = await _analytics(w, aid)
    overview = (await w.client.get(f"/api/v1/agents/{aid}/overview")).json()["data"]["runs_7d"]
    assert a["total_runs"] == overview["total"] == 6
    assert a["failed"] == overview["failed"] == 2
    assert a["succeeded"] == 2
    # an eval's step is an eval run, not a run as a step
    assert (a["eval_runs"], a["step_runs"]) == (2, 1)
    # of the finished ones: a running or cancelled run isn't a failure
    assert a["success_rate"] == 0.5
    # finished runs only (the cancelled one took 15 min); one slow run
    # doesn't move the typical time much
    assert a["median_duration_ms"] == 2500 and a["p95_duration_ms"] > 40_000
    assert a["avg_duration_ms"] == 14000
    # a cancelled run isn't an error
    assert sorted(e["error_message"] for e in a["recent_errors"]) == ["", "boom"]
    assert a["scope"] == "everyone"
    today = a["daily"][-1]
    assert (today["succeeded"], today["failed"], today["other"]) == (2, 2, 2)
    assert a["daily_runs"][-1]["run_count"] == 6


async def test_a_day_without_finished_runs_has_no_success_rate_not_zero(w):
    aid = await w.agent(0)
    await _runs(w, aid, {"status": "success", "created_at": datetime.now(timezone.utc) - timedelta(days=2)},
                {"status": "running"})
    w.as_user(0)
    a = await _analytics(w, aid, period=7)
    rates = [d["value"] for d in a["daily_success_rate"]]
    assert rates[-3] == 1.0      # two days ago
    assert rates[-2] is None     # no run
    assert rates[-1] is None     # one run, not finished yet
    assert a["success_rate"] == 1.0


async def test_no_finished_run_has_no_rate(w):
    aid = await w.agent(0)
    w.as_user(0)
    a = await _analytics(w, aid)
    assert a["total_runs"] == 0 and a["success_rate"] is None and a["median_duration_ms"] is None
    assert len(a["daily"]) == 30


async def test_someone_it_is_shared_with_sees_their_own_runs_and_is_told_so(w):
    org = await w.org(0, [1])
    aid = await w.agent(0, org_id=org)
    await w.assign(org, aid, 1)
    await _runs(w, aid, {"status": "success"}, {"status": "error", "user": 1})
    w.as_user(1)
    a = await _analytics(w, aid)
    assert (a["scope"], a["total_runs"], a["failed"]) == ("yours", 1, 1)


# ── Run alerts ───────────────────────────────────────────────


async def test_by_default_only_failures_and_time_outs_are_alerted(w):
    aid = await w.agent(0)
    w.as_user(0)
    s = (await w.client.get(f"/api/v1/agents/{aid}/notification-settings")).json()["data"]
    assert (s["on_success"], s["on_failure"], s["on_timeout"], s["channel_in_app"]) == (False, True, True, True)


async def test_one_toggle_changes_only_itself_even_two_at_once(w):
    aid = await w.agent(0)
    w.as_user(0)
    url = f"/api/v1/agents/{aid}/notification-settings"
    # the very first two changes, at the same time: both land, neither fails
    r1, r2 = await asyncio.gather(w.client.put(url, json={"on_success": True}),
                                  w.client.put(url, json={"channel_email": True}))
    assert (r1.status_code, r2.status_code) == (200, 200)
    s = (await w.client.get(url)).json()["data"]
    assert s["on_success"] and s["channel_email"] and s["on_failure"] and not s["channel_push"]
    assert (await w.client.put(url, json={"on_failure": False})).json()["data"]["on_success"] is True


async def _notify(w: World, aid: str, status: str) -> int:
    from sqlalchemy import func, select

    from app.models.agent import Agent
    from app.models.notification import Notification
    from app.models.run import Run
    from app.models.user import User
    from app.workers.tasks.notifications import _send_run_notification
    (rid,) = await _runs(w, aid, {"status": status})
    async with w.factory() as db:
        run, agent, user = await db.get(Run, rid), await db.get(Agent, aid), await db.get(User, w.users[0].id)
        await _send_run_notification(db, run, agent, user)
        return (await db.execute(select(func.count()).select_from(Notification).where(
            Notification.run_id == rid))).scalar_one()


async def test_without_settings_a_success_isnt_alerted_a_failure_is(w):
    aid = await w.agent(0)
    assert await _notify(w, aid, "success") == 0
    assert await _notify(w, aid, "error") == 1
    assert await _notify(w, aid, "timeout") == 1
    w.as_user(0)
    await w.client.put(f"/api/v1/agents/{aid}/notification-settings", json={"on_success": True})
    assert await _notify(w, aid, "success") == 1


async def test_two_first_requests_at_once_read_the_same_settings(w, monkeypatch):
    """The other request makes the row between this one's look and its insert."""
    from sqlalchemy import select

    from app.api.v1.notification_settings import _settings_for
    from app.models.notification_setting import NotificationSetting
    aid = await w.agent(0)
    async with w.factory() as db:
        real = db.execute
        calls = {"n": 0}

        async def first_finds_nothing(stmt, *a, **kw):
            calls["n"] += 1
            if calls["n"] == 1:
                async with w.factory() as other:
                    other.add(NotificationSetting(agent_id=aid, user_id=w.users[0].id, on_success=True))
                    await other.commit()
                return await real(select(NotificationSetting).where(NotificationSetting.id == "none"))
            return await real(stmt, *a, **kw)
        monkeypatch.setattr(db, "execute", first_finds_nothing)
        setting = await _settings_for(db, aid, w.users[0].id)
    assert setting.on_success is True    # the other request's row, not an error


# ── Alert rules on one agent ─────────────────────────────────


async def test_an_agents_alert_rules_and_alerts_are_only_that_agents_and_yours(w):
    from app.models.alert_rule import AlertEvent, AlertRule
    aid, other = await w.agent(0), await w.agent(0)
    async with w.factory() as db:
        mine = AlertRule(user_id=w.users[0].id, agent_id=aid, name="mine", metric="error_rate", operator="gt",
                         threshold=20, window_minutes=60, cooldown_minutes=60)
        elsewhere = AlertRule(user_id=w.users[0].id, agent_id=other, name="elsewhere", metric="error_rate",
                              operator="gt", threshold=20, window_minutes=60, cooldown_minutes=60)
        everywhere = AlertRule(user_id=w.users[0].id, agent_id=None, name="all", metric="error_rate",
                               operator="gt", threshold=20, window_minutes=60, cooldown_minutes=60)
        theirs = AlertRule(user_id=w.users[1].id, agent_id=aid, name="theirs", metric="error_rate",
                           operator="gt", threshold=20, window_minutes=60, cooldown_minutes=60)
        db.add_all([mine, elsewhere, everywhere, theirs])
        await db.flush()
        for rule in (mine, elsewhere, theirs):
            db.add(AlertEvent(rule_id=rule.id, user_id=rule.user_id, agent_id=rule.agent_id, metric="error_rate",
                              metric_value=50, threshold=20, operator="gt", message=f"{rule.name} fired"))
        await db.commit()
    w.as_user(0)
    rules = (await w.client.get("/api/v1/alerts/rules", params={"agent_id": aid})).json()["data"]
    assert [r["name"] for r in rules] == ["mine"]
    assert len((await w.client.get("/api/v1/alerts/rules")).json()["data"]) == 3
    events = (await w.client.get("/api/v1/alerts/events", params={"agent_id": aid})).json()
    assert [e["message"] for e in events["data"]] == ["mine fired"] and events["meta"]["total"] == 1
