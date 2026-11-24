"""The runs page by piece of work (api/v1/run_groups.py), on real Postgres: a
list, a conversation, a schedule's day each one line; a run on its own its own
line; days in the viewer's zone; and what needs you. Skipped unless TEST_PG_URL."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

NOW = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)


async def _runs(w: World, agent_id: str, specs: list[dict], user: int = 0) -> list[str]:
    from app.models.run import Run
    ids = []
    async with w.factory() as db:
        for s in specs:
            run = Run(id=str(uuid.uuid4()), agent_id=agent_id, user_id=w.users[user].id,
                      **{"task": "t", "status": "success", "credits_used": 1, **s})
            db.add(run)
            ids.append(run.id)
        await db.commit()
    return ids


async def _world(w: World) -> dict[str, Any]:
    from app.models.agent_schedule import AgentSchedule
    from app.models.batch_run import BatchRun
    from app.models.chat import ChatMessage, ChatSession
    agent = await w.agent()
    async with w.factory() as db:
        batch = BatchRun(agent_id=agent, user_id=w.users[0].id, status="completed", total_count=5)
        chat = ChatSession(agent_id=agent, user_id=w.users[0].id, title="Refund for order #4821")
        sched = AgentSchedule(agent_id=agent, user_id=w.users[0].id, cron_expression="0 9 * * *",
                              task_description="Daily standup notes", is_active=True, consecutive_failures=21)
        db.add_all([batch, chat, sched])
        await db.commit()
    rows = [{"batch_id": batch.id, "created_at": NOW - timedelta(minutes=i), "credits_used": 0 if i else 1}
            for i in range(5)]
    rows[4]["status"] = "error"
    rows[4]["error_message"] = "Google AI rate limit"
    failed = [{"schedule_id": sched.id, "status": "error", "error_message": "AI provider quota is used up",
               "created_at": NOW - timedelta(hours=h), "credits_used": 0} for h in (1, 2, 3)]
    turns = [{"created_at": NOW - timedelta(minutes=30 + i)} for i in range(2)]
    alone = [{"task": "Compare the markets", "created_at": NOW - timedelta(hours=5)},
             {"task": "Yesterday's question", "created_at": NOW - timedelta(days=1)},
             {"task": "A month ago", "created_at": NOW - timedelta(days=30)},
             {"task": "waits", "status": "waiting_approval", "created_at": NOW - timedelta(hours=6)}]
    ids = await _runs(w, agent, rows + failed + turns + alone)
    turn_ids = ids[8:10]
    async with w.factory() as db:
        for n, rid in enumerate(turn_ids):
            db.add(ChatMessage(session_id=chat.id, role="assistant", content="ok", run_id=rid, sequence=n))
        await db.commit()
    # Not on the page: an eval's case, a step's run, someone else's.
    await _runs(w, agent, [{"origin": "eval", "created_at": NOW}, {"parent_run_id": ids[0], "created_at": NOW}])
    other = await w.agent(owner=1)
    await _runs(w, other, [{"created_at": NOW}], user=1)
    return {"agent": agent, "batch": batch.id, "chat": chat.id, "schedule": sched.id, "ids": ids}


async def _groups(w: World, **params: Any) -> dict:
    r = await w.client.get("/api/v1/runs/groups", params={"tz": "UTC", **params})
    assert r.status_code == 200, r.text
    return r.json()


async def test_one_line_per_piece_of_work_newest_first(w):
    world = await _world(w)
    page = await _groups(w)
    days = page["data"]
    assert [d["day"] for d in days] == ["2026-11-24", "2026-11-23"]
    today = days[0]
    kinds = [(g["kind"], g["runs"]) for g in today["groups"]]
    assert kinds == [("list", 5), ("chat", 2), ("schedule", 3), ("run", 1), ("run", 1)]
    lst, chat, sched, alone, waits = today["groups"]
    assert (lst["ref"], lst["done"], lst["failed"], lst["credits"], lst["error"]) == (
        world["batch"], 4, 1, 1, "Google AI rate limit")
    assert (chat["ref"], chat["title"]) == (world["chat"], "Refund for order #4821")
    assert (sched["title"], sched["failed"]) == ("Daily standup notes", 3)
    assert (alone["title"], alone["run_id"]) == ("Compare the markets", world["ids"][10])
    assert waits["waiting"] == 1
    assert (today["runs"], today["failed"]) == (12, 4)
    # A month ago is on a later page, from where this one stops.
    assert page["meta"]["next_before"] == "2026-11-18T00:00:00+00:00"
    older = await _groups(w, before=page["meta"]["next_before"])
    assert [(d["day"], d["groups"][0]["title"]) for d in older["data"]] == [("2026-10-25", "A month ago")]
    assert older["meta"]["next_before"] is None


async def test_days_are_the_viewers(w):
    from app.models.run import Run
    agent = await w.agent()
    # 23:30 UTC on the 23rd is the 24th in Ho Chi Minh City.
    await _runs(w, agent, [{"created_at": datetime(2026, 11, 23, 23, 30, tzinfo=timezone.utc)}])
    assert [d["day"] for d in (await _groups(w, tz="Asia/Ho_Chi_Minh"))["data"]] == ["2026-11-24"]
    assert [d["day"] for d in (await _groups(w))["data"]] == ["2026-11-23"]
    r = await w.client.get("/api/v1/runs/groups", params={"tz": "Mars/Base"})
    assert r.status_code == 400 and Run  # (imported for the model's table)


async def test_search_and_agent_narrow_it(w):
    world = await _world(w)
    found = (await _groups(w, q="markets"))["data"]
    assert [[g["title"] for g in d["groups"]] for d in found] == [["Compare the markets"]]
    other = await w.agent()
    assert (await _groups(w, agent_id=other))["data"] == []
    assert sum(len(d["groups"]) for d in (await _groups(w, agent_id=world["agent"]))["data"]) == 6


async def test_a_group_opens_to_its_runs(w):
    world = await _world(w)
    r = await w.client.get("/api/v1/runs", params={"batch_id": world["batch"], "limit": 50})
    assert r.status_code == 200 and len(r.json()["data"]) == 5
    r = await w.client.get("/api/v1/runs", params={"session_id": world["chat"], "limit": 50})
    assert len(r.json()["data"]) == 2


async def test_what_needs_you(w):
    world = await _world(w)
    r = await w.client.get("/api/v1/runs/attention")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert (data["waiting_total"], data["waiting"][0]["task"], data["running"]) == (1, "waits", 0)
    [failing] = data["failing_schedules"]
    assert (failing["schedule_id"], failing["failures"], failing["title"]) == (world["schedule"], 21, "Daily standup notes")
    # Someone else sees none of it.
    w.as_user(1)
    data = (await w.client.get("/api/v1/runs/attention")).json()["data"]
    assert (data["waiting_total"], data["failing_schedules"]) == (0, [])
    assert (await _groups(w))["data"][0]["groups"][0]["agent_id"] != world["agent"]


async def test_a_teammate_doesnt_get_your_failing_schedules(w):
    # They use the agent too (same organization), but the schedule is yours.
    from app.models.agent_schedule import AgentSchedule
    org = await w.org(owner=0, members=[1])
    agent = await w.agent(owner=0, org_id=org)
    await w.assign(org, agent, 1)
    async with w.factory() as db:
        db.add(AgentSchedule(agent_id=agent, user_id=w.users[0].id, cron_expression="0 9 * * *",
                             task_description="Team digest", is_active=True, consecutive_failures=5))
        await db.commit()
    assert [s["title"] for s in (await w.client.get("/api/v1/runs/attention")).json()["data"]["failing_schedules"]] == ["Team digest"]
    w.as_user(1)
    assert (await w.client.get("/api/v1/runs/attention")).json()["data"]["failing_schedules"] == []
