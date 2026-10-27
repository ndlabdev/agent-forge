"""Notifications (docs/NOTIFICATIONS_PLAN.md): every kind made is in the
catalogue, where each leads, the live channel hears of every committed one,
what is kept — and the page's API. Postgres tests skip unless TEST_PG_URL."""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import func, select

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pg = pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)")
APP = Path(__file__).resolve().parents[1] / "app"


# ── The catalogue (N1) ───────────────────────────────────────


def test_every_kind_the_code_makes_is_in_the_catalogue():
    from app.core import notify
    from app.tools.mcp import health
    made: set[str] = set()
    for path in APP.rglob("*.py"):
        src = path.read_text()
        if "Notification(" not in src and "detach(" not in src and "tell(" not in src:
            continue
        made |= set(re.findall(r'event="([a-z_]+)"', src))
        # event="a" if … else "b"
        for a, b in re.findall(r'event="([a-z_]+)" if [^\n]+? else "([a-z_]+)"', src):
            made |= {a, b}
    made |= {f"mcp_server_{state}" for state in health._SAY}
    made |= {"success", "error", "timeout"}            # event=run.status
    made -= {"test"}                                   # a webhook delivery's event, not a notification
    missing = sorted(made - set(notify.KINDS))
    assert not missing, f"not in core/notify.KINDS: {missing}"
    assert {k.group for k in notify.KINDS.values()} == set(notify.GROUPS)


def _n(**kw: Any) -> Any:
    return SimpleNamespace(**{"link": None, "agent_id": None, "run_id": None, **kw})


def test_where_a_notification_leads():
    from app.core.notify import link_for
    assert link_for(_n(event="error", run_id="r", agent_id="a")) == "/runs/r"
    assert link_for(_n(event="approval_needed", link="/approvals/x", run_id="r")) == "/approvals/x"
    assert link_for(_n(event="schedule_paused", agent_id="a")) == "/agents/a#schedules"
    assert link_for(_n(event="mcp_server_error")) == "/mcp-servers"
    assert link_for(_n(event="budget_exceeded")) == "/alerts#credits"
    assert link_for(_n(event="something_new", agent_id="a")) == "/agents/a"
    assert link_for(_n(event="something_new")) is None


# ── Live and kept (N3, Q6) ───────────────────────────────────


@pytest.mark.asyncio
async def test_the_live_channel_is_the_pubsub_redis_the_socket_listens_on(monkeypatch):
    from app.core import notify, redis_client
    sent: list[tuple[str, str]] = []

    class PubSub:
        async def publish(self, channel: str, body: str) -> None:
            sent.append((channel, body))

    async def pubsub() -> PubSub:
        return PubSub()

    async def cache() -> None:
        raise AssertionError("published to the cache Redis")
    monkeypatch.setattr(redis_client, "get_pubsub_redis", pubsub)
    monkeypatch.setattr(redis_client, "get_redis", cache)
    await notify._deliver("user:u1", "notification", {"id": "n1"})
    assert sent and sent[0][0] == "user:u1"


@pg
@pytest.mark.asyncio
async def test_every_committed_notification_reaches_the_live_channel_and_a_rolled_back_one_doesnt(w, monkeypatch):
    from app.core import notify
    from app.models.notification import Notification
    heard: list[tuple[str, dict]] = []

    async def deliver(channel: str, event: str, data: dict) -> None:
        heard.append((channel, data))
    monkeypatch.setattr(notify, "_deliver", deliver)
    aid = await w.agent(0)
    u = w.users[0].id
    async with w.factory() as db:
        n = Notification(user_id=u, agent_id=aid, event="schedule_paused", title="Paused", body="b")
        n._live = {"pipeline_step": 2}
        db.add(n)
        await db.commit()
    async with w.factory() as db:
        db.add(Notification(user_id=u, event="error", title="never", body="b"))
        await db.flush()
        await db.rollback()
    await notify.settled()
    [(channel, data)] = heard
    assert channel == f"user:{u}"
    assert (data["title"], data["group"], data["link"], data["pipeline_step"], data["is_read"]) == (
        "Paused", "needs", f"/agents/{aid}#schedules", 2, False)


@pg
@pytest.mark.asyncio
async def test_each_person_keeps_their_newest_500_and_nothing_older_than_90_days(w):
    from app.core import notify
    from app.models.notification import Notification
    now = datetime.now(timezone.utc)
    async with w.factory() as db:
        db.add_all([Notification(user_id=w.users[0].id, event="success", title=f"n{i}", body="",
                                 created_at=now - timedelta(minutes=i)) for i in range(505)])
        db.add(Notification(user_id=w.users[1].id, event="success", title="old", body="", created_at=now - timedelta(days=91)))
        db.add(Notification(user_id=w.users[1].id, event="success", title="recent", body="", created_at=now - timedelta(days=89)))
        await db.commit()
        await notify.prune(db, now)
        await db.commit()
        kept = dict((await db.execute(select(Notification.user_id, func.count()).where(
            Notification.user_id.in_([w.users[0].id, w.users[1].id])).group_by(Notification.user_id))).all())
        newest_gone = (await db.execute(select(func.count()).where(
            Notification.user_id == w.users[0].id, Notification.title.in_(["n0", "n499"])))).scalar_one()
    assert (kept[w.users[0].id], kept[w.users[1].id], newest_gone) == (500, 1, 2)


# ── The page's API (N4, N5, N7) ──────────────────────────────


async def _add(w: World, who: int, *specs: dict) -> list[str]:
    from app.models.notification import Notification
    ids = []
    async with w.factory() as db:
        for spec in specs:
            n = Notification(user_id=w.users[who].id, title=spec.pop("title", "t"), body=spec.pop("body", "b"), **spec)
            db.add(n)
            await db.flush()
            ids.append(n.id)
        await db.commit()
    return ids


def _at(iso: str) -> datetime:
    return datetime.fromisoformat(iso).replace(tzinfo=timezone.utc)


@pg
@pytest.mark.asyncio
async def test_repeats_are_one_item_per_kind_object_and_day_in_the_viewers_time_zone(w):
    a, b = await w.agent(0), await w.agent(0)
    await _add(w, 0, *[{"event": "error", "agent_id": a, "run_id": None, "created_at": _at("2026-10-26T16:30:00")}
                       for _ in range(3)],
               {"event": "error", "agent_id": a, "created_at": _at("2026-10-26T17:30:00")},   # 00:30 the next day in Saigon
               {"event": "error", "agent_id": b, "created_at": _at("2026-10-26T16:40:00")},
               {"event": "mcp_server_error", "title": "Desk stopped working", "created_at": _at("2026-10-26T10:00:00")},
               {"event": "mcp_server_error", "title": "Desk stopped working", "created_at": _at("2026-10-26T11:00:00")})
    w.as_user(0)
    utc = (await w.client.get("/api/v1/notifications")).json()
    assert [(i["event"], i["agent_id"], i["count"]) for i in utc["data"]] == [
        ("error", a, 4), ("error", b, 1), ("mcp_server_error", None, 2)]
    first = utc["data"][0]
    assert (first["unread"], len(first["ids"]), first["group"], first["label"], first["link"]) == (
        4, 4, "runs", "Run failed", f"/agents/{a}")
    saigon = (await w.client.get("/api/v1/notifications", params={"tz": "Asia/Ho_Chi_Minh"})).json()
    assert [(i["agent_id"], i["count"], i["day"]) for i in saigon["data"] if i["event"] == "error"] == [
        (a, 1, "2026-10-27"), (b, 1, "2026-10-26"), (a, 3, "2026-10-26")]
    assert utc["meta"]["groups"]["runs"] == {"total": 5, "unread": 5}
    assert utc["meta"]["groups"]["needs"] == {"total": 2, "unread": 2}
    assert (await w.client.get("/api/v1/notifications", params={"tz": "Mars/Base"})).status_code == 422


@pg
@pytest.mark.asyncio
async def test_filters_search_and_paging(w):
    a = await w.agent(0)
    await _add(w, 0, {"event": "approval_needed", "agent_id": a, "title": "Approval needed: send_email"},
               {"event": "success", "agent_id": a, "title": "Mailer: Run completed"},
               *[{"event": "gallery_update", "title": f"Update {i}", "created_at": datetime.now(timezone.utc) - timedelta(days=i)}
                 for i in range(3)])
    w.as_user(0)
    get = lambda **p: w.client.get("/api/v1/notifications", params=p)  # noqa: E731
    assert [i["event"] for i in (await get(group="needs")).json()["data"]] == ["approval_needed"]
    assert [i["title"] for i in (await get(q="send_")).json()["data"]] == ["Approval needed: send_email"]
    assert [i["title"] for i in (await get(q="100%")).json()["data"]] == []
    assert len((await get(agent_id=a)).json()["data"]) == 2
    page1 = (await get(group="updates", limit=2)).json()
    page2 = (await get(group="updates", limit=2, cursor=page1["meta"]["next_cursor"])).json()
    assert [i["title"] for i in page1["data"] + page2["data"]] == ["Update 0", "Update 1", "Update 2"]
    assert page2["meta"]["next_cursor"] is None
    assert (await get(group="nope")).status_code == 422


@pg
@pytest.mark.asyncio
async def test_a_kind_turned_off_is_neither_listed_nor_counted(w):
    a = await w.agent(0)
    await _add(w, 0, {"event": "success", "agent_id": a}, {"event": "alert_triggered", "agent_id": a})
    w.as_user(0)
    assert (await w.client.get("/api/v1/notifications/unread-count")).json()["data"] == {"count": 2, "needs": 1}
    r = await w.client.put("/api/v1/notifications/mutes", json={"kind": "success", "muted": True})
    assert r.json()["data"]["muted"] == ["success"]
    assert [i["event"] for i in (await w.client.get("/api/v1/notifications")).json()["data"]] == ["alert_triggered"]
    assert (await w.client.get("/api/v1/notifications/unread-count")).json()["data"] == {"count": 1, "needs": 1}
    kinds = (await w.client.get("/api/v1/notifications/kinds")).json()["data"]
    assert kinds["muted"] == ["success"] and any(k["event"] == "schedule_paused" for k in kinds["kinds"])
    await w.client.put("/api/v1/notifications/mutes", json={"kind": "success", "muted": False})
    assert (await w.client.get("/api/v1/notifications/unread-count")).json()["data"]["count"] == 2
    assert (await w.client.put("/api/v1/notifications/mutes", json={"kind": "nope", "muted": True})).status_code == 422


@pg
@pytest.mark.asyncio
async def test_marking_read_by_ids_or_group_only_touches_yours_and_read_ones_can_go(w):
    from app.models.notification import Notification
    mine = await _add(w, 0, {"event": "error"}, {"event": "error"}, {"event": "approval_needed"})
    theirs = await _add(w, 1, {"event": "error"})
    w.as_user(0)
    await w.client.patch("/api/v1/notifications/read", json={"ids": [mine[0], theirs[0]]})
    await w.client.patch("/api/v1/notifications/read-all", params={"group": "needs"})
    async with w.factory() as db:
        read = dict((await db.execute(select(Notification.id, Notification.is_read).where(
            Notification.id.in_(mine + theirs)))).all())
    assert [read[i] for i in mine] == [True, False, True] and read[theirs[0]] is False
    r = await w.client.delete("/api/v1/notifications/read")
    assert r.json()["data"]["deleted"] == 2
    assert [i["count"] for i in (await w.client.get("/api/v1/notifications")).json()["data"]] == [1]
