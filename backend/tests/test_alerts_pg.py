"""Alerts (docs/ALERTS_PLAN.md), on real Postgres: what a rule counts, the
incidents it opens, reminds about and ends, what it tells, and the page's
API by space. Skipped unless TEST_PG_URL."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import select, update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(autouse=True)
def _no_rate_limit(monkeypatch):
    from app.api.v1 import alert_rules

    async def no_limit(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(alert_rules, "check_rate_limit", no_limit)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ago(**kw: Any) -> datetime:
    return _now() - timedelta(**kw)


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


def _fail(**kw: Any) -> dict:
    return {"status": "error", "error_message": "boom", **kw}


async def _value(w: World, metric: str, agent_id: str | None, owner: int = 0, org_id: str | None = None,
                 **rule: Any) -> float | None:
    from app.core import alerts
    from app.models.alert_rule import AlertRule
    r = AlertRule(user_id=w.users[owner].id, org_id=org_id, agent_id=agent_id, name="r", metric=metric,
                  operator="gte", threshold=1, window_minutes=rule.pop("window_minutes", 60),
                  min_runs=rule.pop("min_runs", 5), **rule)
    async with w.factory() as db:
        return (await alerts.measure(db, r, _now())).get(agent_id)


async def _rule(w: World, owner: int = 0, **fields: Any) -> str:
    from app.models.alert_rule import AlertRule
    spec = {"name": "r", "metric": "consecutive_failures", "operator": "gte", "threshold": 3,
            "window_minutes": 60, **fields}
    async with w.factory() as db:
        rule = AlertRule(user_id=w.users[owner].id, **spec)
        db.add(rule)
        await db.commit()
        return rule.id


async def _check(w: World, at: datetime | None = None) -> Any:
    from app.core import alerts
    async with w.factory() as db:
        out = await alerts.check_all(db, at or _now())
        await db.commit()
    return out


async def _incidents(w: World, rule_id: str) -> list[Any]:
    from app.models.alert_rule import AlertIncident
    async with w.factory() as db:
        return list((await db.execute(select(AlertIncident).where(AlertIncident.rule_id == rule_id)
                                      .order_by(AlertIncident.started_at))).scalars())


async def _told(w: World, rule_id: str) -> list[str]:
    from app.models.alert_rule import AlertEvent
    async with w.factory() as db:
        return [k for (k,) in (await db.execute(select(AlertEvent.kind).where(AlertEvent.rule_id == rule_id)
                                                .order_by(AlertEvent.created_at))).all()]


async def _notifications(w: World, who: int = 0) -> list[tuple[str, str]]:
    from app.models.notification import Notification
    async with w.factory() as db:
        return [(e, t) for e, t in (await db.execute(
            select(Notification.event, Notification.title).where(Notification.user_id == w.users[who].id)
            .order_by(Notification.created_at))).all()]


async def _personal(w: World, who: int) -> None:
    from app.models.user import User
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[who].id).values(active_org_id=None))
        await db.commit()
    w.users[who].active_org_id = None


# ── What a rule counts (AL0) ─────────────────────────────────


async def test_a_streak_is_of_the_latest_runs_not_old_ones_with_no_end_time(w):
    aid = await w.agent(0)
    # Old failures that never got an end time (rows from before it was set).
    await _runs(w, aid, *[_fail(created_at=_ago(days=10 + i)) for i in range(5)])
    await _runs(w, aid, {"status": "success", "created_at": _ago(hours=2), "completed_at": _ago(hours=2)},
                _fail(created_at=_ago(hours=1), completed_at=_ago(hours=1)))
    assert await _value(w, "consecutive_failures", aid) == 1
    await _runs(w, aid, {"status": "success", "created_at": _ago(minutes=5), "completed_at": _ago(minutes=5)})
    assert await _value(w, "consecutive_failures", aid) == 0


async def test_a_stopped_run_neither_breaks_nor_extends_a_streak(w):
    aid = await w.agent(0)
    await _runs(w, aid, _fail(created_at=_ago(minutes=30), completed_at=_ago(minutes=30)),
                {"status": "cancelled", "created_at": _ago(minutes=20), "completed_at": _ago(minutes=20)},
                _fail(created_at=_ago(minutes=10), completed_at=_ago(minutes=10)))
    assert await _value(w, "consecutive_failures", aid) == 2


async def test_eval_runs_and_a_runs_steps_are_not_counted_but_spend(w):
    aid, parent_agent = await w.agent(0), await w.agent(0)
    (parent,) = await _runs(w, parent_agent, {"status": "success"})
    await _runs(w, aid, *[_fail(origin="eval", credits_used=2) for _ in range(3)],
                *[_fail(parent_run_id=parent, credits_used=3) for _ in range(3)])
    assert await _value(w, "consecutive_failures", aid) == 0
    assert await _value(w, "run_count", aid) == 0
    # Spending counts every run that spent.
    assert await _value(w, "credits_per_day", aid) == 15
    await _runs(w, aid, _fail())
    assert await _value(w, "consecutive_failures", aid) == 1


async def test_an_error_rate_needs_its_minimum_of_finished_runs(w):
    aid = await w.agent(0)
    await _runs(w, aid, _fail(), {"status": "running"}, {"status": "cancelled"})
    assert await _value(w, "error_rate", aid) is None
    assert await _value(w, "error_rate", aid, min_runs=1) == 100.0
    await _runs(w, aid, _fail(), {"status": "success"}, {"status": "success"}, {"status": "timeout"})
    assert await _value(w, "error_rate", aid) == 60.0


async def test_a_manager_counts_everyones_runs_on_the_agent_a_member_only_their_own(w):
    org = await w.org(0, [1])
    aid = await w.agent(0, org_id=org)
    await w.assign(org, aid, 1)
    await _runs(w, aid, *[_fail(user=1) for _ in range(3)])
    assert await _value(w, "consecutive_failures", aid, owner=0, org_id=org) == 3
    assert await _value(w, "consecutive_failures", aid, owner=1, org_id=org) == 3
    await _runs(w, aid, *[_fail(user=0) for _ in range(2)])
    assert await _value(w, "consecutive_failures", aid, owner=0, org_id=org) == 5
    assert await _value(w, "consecutive_failures", aid, owner=1, org_id=org) == 3
    # A rule of your own space counts none of the organization's agent's runs.
    assert await _value(w, "consecutive_failures", aid, owner=0) == 0


# ── Incidents: begin, remind, end (AL1) ──────────────────────


async def test_an_incident_begins_once_reminds_a_day_later_and_ends_with_a_success(w):
    aid = await w.agent(0)
    rule = await _rule(w, agent_id=aid, channel_email=True)
    await _runs(w, aid, *[_fail(error_message="AI provider quota is used up", created_at=_ago(minutes=30 - i),
                                completed_at=_ago(minutes=30 - i)) for i in range(3)])
    out = await _check(w)
    [inc] = await _incidents(w, rule)
    assert inc.ended_at is None and inc.value == 3
    assert inc.context["in_a_row"] == 3 and inc.context["reasons"][0]["code"] == "provider_quota"
    assert await _told(w, rule) == ["started"]
    [(event, title)] = await _notifications(w)
    assert event == "alert_triggered" and title.endswith(": 3 runs in a row failed")
    [mail] = [m for m in out.emails if m.to == w.users[0].email]
    assert mail.subject.startswith("Heedpilot Alert:") and f"/alerts?incident={inc.id}" in mail.html
    # The next check: nothing new to tell.
    await _check(w)
    assert await _told(w, rule) == ["started"] and len(await _incidents(w, rule)) == 1
    # A day later, still failing: one reminder.
    await _check(w, _now() + timedelta(hours=25))
    assert await _told(w, rule) == ["started", "reminder"]
    # A success ends it, and that is told.
    await _runs(w, aid, {"status": "success", "created_at": _now(), "completed_at": _now() + timedelta(seconds=1)})
    await _check(w, _now() + timedelta(hours=26))
    [inc] = await _incidents(w, rule)
    assert inc.ended_at is not None and inc.peak == 3 and inc.reminders == 1
    assert await _told(w, rule) == ["started", "reminder", "resolved"]
    assert (await _notifications(w))[-1][0] == "alert_resolved"


async def test_a_streak_older_than_its_look_back_is_told_whole(w):
    aid = await w.agent(0)
    rule = await _rule(w, agent_id=aid)
    await _runs(w, aid, {"status": "success", "created_at": _ago(days=60)},
                *[_fail(created_at=_ago(days=40, minutes=i)) for i in range(2)], *[_fail() for _ in range(3)])
    await _check(w)
    [inc] = await _incidents(w, rule)
    assert inc.value == 5 and inc.context["in_a_row"] == 5
    await _check(w)
    assert (await _incidents(w, rule))[0].value == 5


async def test_a_rule_on_every_agent_opens_an_incident_per_agent_in_its_space_only(w):
    a, b = await w.agent(0), await w.agent(0)
    org = await w.org(0, [])
    elsewhere = await w.agent(0, org_id=org)
    rule = await _rule(w)  # every agent of your own space
    for aid in (a, b, elsewhere):
        await _runs(w, aid, *[_fail() for _ in range(3)])
    await _check(w)
    assert {i.agent_id for i in await _incidents(w, rule)} == {a, b}


async def test_snoozed_it_keeps_the_incident_and_tells_when_it_wakes(w):
    from app.models.alert_rule import AlertRule
    aid = await w.agent(0)
    rule = await _rule(w, agent_id=aid, muted_until=_now() + timedelta(hours=1))
    await _runs(w, aid, *[_fail() for _ in range(3)])
    await _check(w)
    assert len(await _incidents(w, rule)) == 1 and await _told(w, rule) == []
    async with w.factory() as db:
        await db.execute(update(AlertRule).where(AlertRule.id == rule).values(muted_until=_ago(minutes=1)))
        await db.commit()
    await _check(w)
    assert await _told(w, rule) == ["started"]


async def test_a_muted_incident_reminds_no_more_but_its_end_is_told(w):
    from app.models.alert_rule import AlertIncident
    aid = await w.agent(0)
    rule = await _rule(w, agent_id=aid)
    await _runs(w, aid, *[_fail() for _ in range(3)])
    await _check(w)
    async with w.factory() as db:
        await db.execute(update(AlertIncident).where(AlertIncident.rule_id == rule).values(muted=True))
        await db.commit()
    await _check(w, _now() + timedelta(days=2))
    assert await _told(w, rule) == ["started"]
    await _runs(w, aid, {"status": "success", "completed_at": _now() + timedelta(days=2)})
    await _check(w, _now() + timedelta(days=2, minutes=5))
    assert await _told(w, rule) == ["started", "resolved"]


async def test_no_reminders_and_no_word_of_the_end_when_the_rule_asks_for_neither(w):
    aid = await w.agent(0)
    rule = await _rule(w, agent_id=aid, remind_minutes=0, notify_resolved=False)
    await _runs(w, aid, *[_fail() for _ in range(3)])
    await _check(w)
    await _check(w, _now() + timedelta(days=3))
    await _runs(w, aid, {"status": "success", "completed_at": _now() + timedelta(days=3)})
    await _check(w, _now() + timedelta(days=3, minutes=5))
    assert await _told(w, rule) == ["started"]
    assert (await _incidents(w, rule))[0].ended_at is not None


async def test_a_rule_of_a_free_plan_is_not_checked(w):
    from app.models.user import User
    aid = await w.agent(0)
    rule = await _rule(w, agent_id=aid)
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[0].id).values(tier="free"))
        await db.commit()
    await _runs(w, aid, *[_fail() for _ in range(3)])
    await _check(w)
    assert await _incidents(w, rule) == []


async def test_an_agent_that_stops_running(w):
    aid = await w.agent(0)
    rule = await _rule(w, agent_id=aid, metric="run_count", operator="lt", threshold=1, window_minutes=120)
    await _runs(w, aid, {"status": "success", "created_at": _ago(hours=3)})
    await _check(w)
    [inc] = await _incidents(w, rule)
    assert inc.value == 0
    await _runs(w, aid, {"status": "success"})
    await _check(w)
    assert (await _incidents(w, rule))[0].ended_at is not None


# ── The page's API (AL2) ─────────────────────────────────────


async def test_rules_follow_the_space_and_an_agent_must_be_of_it(w):
    org = await w.org(0, [])
    mine, theirs = await w.agent(0), await w.agent(0, org_id=org)
    w.as_user(0)
    r = await w.client.post("/api/v1/alerts/rules", json={"name": "In org", "agent_id": theirs,
                                                          "metric": "consecutive_failures", "operator": "gte", "threshold": 3})
    assert r.status_code == 201 and r.json()["data"]["org_id"] == org
    r = await w.client.post("/api/v1/alerts/rules", json={"name": "Wrong", "agent_id": mine,
                                                          "metric": "consecutive_failures", "operator": "gte", "threshold": 3})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "AGENT_NOT_IN_SPACE"
    assert [x["name"] for x in (await w.client.get("/api/v1/alerts/rules")).json()["data"]] == ["In org"]
    await _personal(w, 0)
    r = await w.client.post("/api/v1/alerts/rules", json={"name": "Mine", "agent_id": mine,
                                                          "metric": "error_rate", "operator": "gt", "threshold": 20})
    assert r.status_code == 201 and r.json()["data"]["org_id"] is None
    assert [x["name"] for x in (await w.client.get("/api/v1/alerts/rules")).json()["data"]] == ["Mine"]
    # Stopping runs is about one agent.
    r = await w.client.post("/api/v1/alerts/rules", json={"name": "Quiet", "metric": "run_count",
                                                          "operator": "lt", "threshold": 1})
    assert r.status_code == 422


async def test_incidents_open_first_with_why_and_what_was_told_mute_snooze(w):
    aid = await w.agent(0)
    w.as_user(0)
    r = await w.client.post("/api/v1/alerts/rules", json={"name": "Streak", "agent_id": aid,
                                                          "metric": "consecutive_failures", "operator": "gte", "threshold": 3})
    rule = r.json()["data"]["id"]
    await _runs(w, aid, *[_fail(created_at=_ago(hours=3, minutes=i)) for i in range(3)])
    await _check(w)
    await _runs(w, aid, {"status": "success", "created_at": _ago(hours=2)})
    await _check(w)   # the success ended it
    await _runs(w, aid, *[_fail(error_message="AI provider quota is used up") for _ in range(4)])
    await _check(w)
    items = (await w.client.get("/api/v1/alerts/incidents")).json()["data"]
    # An ended one says how bad it got (its value is the one it ended on).
    assert [(i["ended_at"] is None, i["peak"]) for i in items] == [(True, 4), (False, 3)]
    first = items[0]
    assert first["headline"].endswith(": 4 runs in a row failed") and "AI provider quota is used up" in first["detail"]
    detail = (await w.client.get(f"/api/v1/alerts/incidents/{first['id']}")).json()["data"]
    assert [t["kind"] for t in detail["told"]] == ["started"]
    r = await w.client.post(f"/api/v1/alerts/incidents/{first['id']}/mute", json={"muted": True})
    assert r.json()["data"]["muted"] is True
    r = await w.client.post(f"/api/v1/alerts/rules/{rule}/snooze", json={"minutes": 60})
    assert r.json()["data"]["muted_until"] is not None
    rules = (await w.client.get("/api/v1/alerts/rules")).json()["data"]
    assert (rules[0]["state"], rules[0]["open_incidents"], rules[0]["last_value"]) == ("firing", 1, 4)
    assert rules[0]["last_run_at"] is not None
    # Turned off, its open incident ends without a word.
    await w.client.patch(f"/api/v1/alerts/rules/{rule}", json={"is_active": False})
    assert (await w.client.get("/api/v1/alerts/incidents?state=open")).json()["data"] == []
    assert await _told(w, rule) == ["started", "resolved", "started"]
    # Someone else's incident isn't yours.
    w.as_user(1)
    assert (await w.client.get(f"/api/v1/alerts/incidents/{first['id']}")).status_code == 404


async def test_a_preview_replays_the_rule_on_the_last_30_days(w):
    a, b = await w.agent(0), await w.agent(0)
    await _runs(w, a, *[_fail(created_at=_ago(days=5, minutes=i)) for i in range(4)])
    await _runs(w, b, _fail(created_at=_ago(days=3)), {"status": "success", "created_at": _ago(days=3, minutes=-5)},
                *[_fail(created_at=_ago(days=1, minutes=i)) for i in range(3)],
                {"status": "success", "created_at": _ago(hours=20)})
    w.as_user(0)
    r = await w.client.post("/api/v1/alerts/rules/preview", json={"metric": "consecutive_failures",
                                                                  "operator": "gte", "threshold": 3})
    p = r.json()["data"]
    assert (p["incidents"], p["open_now"], p["agent_count"], p["runs"], p["failed"]) == (2, 1, 2, 10, 8)
    assert {(x["agent_id"], x["open"]) for x in p["agents"]} == {(a, True), (b, False)}
    # The one still on says when it began (its 3rd failure in a row).
    [on] = [x for x in p["agents"] if x["open"]]
    assert on["since"] and datetime.fromisoformat(on["since"]) < _ago(days=4)
    r = await w.client.post("/api/v1/alerts/rules/preview", json={"agent_id": b, "metric": "consecutive_failures",
                                                                  "operator": "gte", "threshold": 3})
    assert (r.json()["data"]["incidents"], r.json()["data"]["open_now"]) == (1, 0)


async def test_older_alerts_are_summed_per_rule_and_left_out_of_the_history_on_request(w):
    from app.models.alert_rule import AlertIncident
    aid = await w.agent(0)
    rule = await _rule(w, agent_id=aid)
    async with w.factory() as db:
        for i in range(3):
            db.add(AlertIncident(rule_id=rule, user_id=w.users[0].id, agent_id=None, value=20, peak=20, reminders=i,
                                 started_at=_ago(days=10 - i), ended_at=_ago(days=9 - i),
                                 context={"migrated": True, "message": "old words"}))
        db.add(AlertIncident(rule_id=rule, user_id=w.users[0].id, agent_id=aid, value=0, peak=3,
                             started_at=_ago(days=1), ended_at=_ago(hours=20), context={"in_a_row": 3}))
        await db.commit()
    w.as_user(0)
    s = (await w.client.get("/api/v1/alerts/summary")).json()["data"]
    assert [(b["rule_id"], b["incidents"], b["alerts"]) for b in s["before"]] == [(rule, 3, 6)]
    items = (await w.client.get("/api/v1/alerts/incidents?state=ended&since_incidents=true")).json()["data"]
    assert [i["migrated"] for i in items] == [False]
    assert len((await w.client.get("/api/v1/alerts/incidents?state=ended")).json()["data"]) == 4


async def test_the_summary_names_busy_agents_no_rule_of_yours_names(w):
    busy, watched, idle = await w.agent(0), await w.agent(0), await w.agent(0)
    await _runs(w, busy, *[{"status": "success"} for _ in range(12)], *[_fail() for _ in range(2)])
    await _runs(w, watched, *[{"status": "success"} for _ in range(20)])
    await _runs(w, idle, *[{"status": "success"} for _ in range(3)])
    await _rule(w, agent_id=watched)
    w.as_user(0)
    s = (await w.client.get("/api/v1/alerts/summary")).json()["data"]
    assert [(u["agent_id"], u["runs"], u["failed"]) for u in s["unwatched"]] == [(busy, 14, 2)]
    assert (s["rules"], s["rules_on"], s["open_incidents"]) == (1, 1, 0)
