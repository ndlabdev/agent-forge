"""Schedules on real Postgres: the API, the tick that hands them out
(workers/schedule_runner.py) and what a schedule records of its runs.
Skipped unless TEST_PG_URL is set."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PG_URL = os.environ.get("TEST_PG_URL")
pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(scope="module")
def migrated():
    backend = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend,
                   env={**os.environ, "DATABASE_URL": PG_URL}, check=True, capture_output=True)
    yield


class FakeRedis:
    def __init__(self) -> None:
        self.keys: set[str] = set()

    async def set(self, name: str, _value: str, nx: bool = False, ex: int | None = None) -> bool:
        if nx and name in self.keys:
            return False
        self.keys.add(name)
        return True

    async def delete(self, *names: str) -> int:
        for n in names:
            self.keys.discard(n)
        return len(names)

    async def incr(self, name: str) -> int:
        self.counters = getattr(self, "counters", {})
        self.counters[name] = self.counters.get(name, 0) + 1
        return self.counters[name]

    async def expire(self, name: str, seconds: int) -> bool:
        return True


class World:
    """Users (pro), an organization, agents; the API as any of the users; the worker's tick."""

    def __init__(self, factory: async_sessionmaker, users: list[Any], client: AsyncClient, current: dict) -> None:
        self.factory, self.users, self.client, self.current = factory, users, client, current
        self.enqueued: list[str] = []

    def as_user(self, i: int) -> None:
        self.current["user"] = self.users[i]

    async def agent(self, owner: int = 0, org_id: str | None = None, **fields: Any) -> str:
        from app.models.agent import Agent
        async with self.factory() as db:
            agent = Agent(user_id=self.users[owner].id, org_id=org_id, name=f"a{uuid.uuid4().hex[:4]}",
                          system_prompt="s", model_preference="gemini-3.5-flash-lite", **fields)
            db.add(agent)
            await db.commit()
        return agent.id

    async def org(self, owner: int, members: list[int]) -> str:
        from app.models.org_member import OrgMember
        from app.models.organization import Organization
        from app.models.user import User
        async with self.factory() as db:
            org = Organization(name="o", slug=f"o-{uuid.uuid4().hex[:8]}", owner_id=self.users[owner].id,
                               tier="pro", credits=500)
            db.add(org)
            await db.flush()
            db.add(OrgMember(org_id=org.id, user_id=self.users[owner].id, role="owner"))
            for m in members:
                db.add(OrgMember(org_id=org.id, user_id=self.users[m].id, role="member"))
            for i in [owner, *members]:
                await db.execute(update(User).where(User.id == self.users[i].id).values(active_org_id=org.id))
                self.users[i].active_org_id = org.id
            await db.commit()
        return org.id

    async def assign(self, org_id: str, agent_id: str, user: int) -> None:
        from app.models.agent_assignment import AgentAssignment
        async with self.factory() as db:
            db.add(AgentAssignment(org_id=org_id, agent_id=agent_id, user_id=self.users[user].id))
            await db.commit()

    async def schedule(self, agent_id: str, cron: str = "0 9 * * *", **body: Any) -> dict:
        r = await self.client.post(f"/api/v1/agents/{agent_id}/schedules",
                                   json={"cron_expression": cron, "task_description": "do it", **body})
        assert r.status_code == 201, r.text
        return r.json()["data"]

    async def get(self, schedule_id: str) -> Any:
        from app.models.agent_schedule import AgentSchedule
        async with self.factory() as db:
            return await db.get(AgentSchedule, schedule_id)

    async def due(self, schedule_id: str, minutes_ago: int = 1) -> None:
        from app.models.agent_schedule import AgentSchedule
        async with self.factory() as db:
            await db.execute(update(AgentSchedule).where(AgentSchedule.id == schedule_id).values(
                next_run_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)))
            await db.commit()

    async def tick(self) -> int:
        from app.workers import schedule_runner
        return await schedule_runner.process_due()

    async def runs(self, schedule_id: str) -> list[Any]:
        from app.models.run import Run
        async with self.factory() as db:
            return list((await db.execute(select(Run).where(Run.schedule_id == schedule_id)
                                          .order_by(Run.created_at))).scalars())

    async def end(self, run_id: str, status: str, error: str | None = None) -> None:
        """The run ends (as the worker would leave it), then the end-of-run hook."""
        from app.models.run import Run
        from app.workers import schedule_runner
        async with self.factory() as db:
            await db.execute(update(Run).where(Run.id == run_id).values(
                status=status, error_message=error, completed_at=datetime.now(timezone.utc)))
            await db.commit()
        await schedule_runner.on_run_ended(run_id)

    async def notices(self, user: int = 0) -> list[Any]:
        from app.models.notification import Notification
        async with self.factory() as db:
            return list((await db.execute(select(Notification).where(
                Notification.user_id == self.users[user].id, Notification.event == "schedule_paused")
                .order_by(Notification.created_at))).scalars())


@pytest_asyncio.fixture()
async def w(migrated, monkeypatch):
    from app import create_app
    from app.api import deps
    from app.api.v1 import schedules as schedules_api
    from app.core.database import get_db, get_read_db
    from app.models.user import User
    from app.workers import tasks

    engine = create_async_engine(PG_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        users = [User(email=f"{uuid.uuid4().hex[:10]}@sched.test", name=f"u{i}", tier="pro", credits=500,
                      is_active=True, is_verified=True) for i in range(3)]
        db.add_all(users)
        await db.commit()
    current = {"user": users[0]}

    async def _get_db():
        async with factory() as db:
            yield db

    async def no_limit(*_a: Any, **_kw: Any) -> None:  # the limiter needs Redis
        return None
    monkeypatch.setattr(schedules_api, "check_rate_limit", no_limit)
    redis = FakeRedis()

    async def get_redis() -> FakeRedis:
        return redis
    monkeypatch.setattr(tasks.infra, "_get_redis", get_redis)
    monkeypatch.setattr(tasks.infra, "_get_session_factory", lambda: factory)

    app = create_app()
    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_read_db] = _get_db
    app.dependency_overrides[deps.get_current_user] = lambda: current["user"]
    app.dependency_overrides[deps.get_current_user_or_api_key] = lambda: current["user"]
    from app.core.rate_limit import run_rate_limit
    app.dependency_overrides[run_rate_limit] = lambda: None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            world = World(factory, users, client, current)
            monkeypatch.setattr(tasks.run_agent_task, "delay", world.enqueued.append)
            world.deliveries = []
            monkeypatch.setattr(tasks.deliver_schedule_result_task, "delay", world.deliveries.append)
            # Every tick may take the lock (one tick per call).
            redis_reset = redis.keys.clear
            orig_tick = world.tick

            async def tick() -> int:
                redis_reset()
                return await orig_tick()
            world.tick = tick  # type: ignore[method-assign]
            yield world
    finally:
        async with factory() as db:
            await db.execute(delete(User).where(User.id.in_([u.id for u in users])))
            await db.commit()
        await engine.dispose()


# ── The tick ─────────────────────────────────────────────────


async def test_a_due_schedule_makes_one_run_and_moves_on(w):
    agent = await w.agent()
    s = await w.schedule(agent)
    await w.due(s["id"])
    # Two ticks racing for the same due schedule: one run.
    made = await asyncio.gather(w.tick(), w.tick())
    runs = await w.runs(s["id"])
    after = await w.get(s["id"])
    assert sum(made) == 1 and len(runs) == 1 and w.enqueued == [runs[0].id]
    assert after.next_run_at > datetime.now(timezone.utc) and after.total_runs == 1


async def test_a_schedule_whose_run_is_not_over_skips_this_time(w):
    agent = await w.agent()
    s = await w.schedule(agent)
    await w.due(s["id"])
    await w.tick()
    [first] = await w.runs(s["id"])  # still pending
    await w.due(s["id"])
    assert await w.tick() == 0
    after = await w.get(s["id"])
    assert len(await w.runs(s["id"])) == 1
    assert (after.skipped_count, after.last_skip_reason) == (1, "still_running")
    assert after.next_run_at > datetime.now(timezone.utc)  # moved on, not tried every minute
    # Waiting for an approval is not over either.
    from app.models.run import Run
    async with w.factory() as db:
        await db.execute(update(Run).where(Run.id == first.id).values(status="waiting_approval"))
        await db.commit()
    await w.due(s["id"])
    assert await w.tick() == 0


async def test_five_failures_in_a_row_pause_the_schedule_and_say_so_once(w):
    agent = await w.agent()
    s = await w.schedule(agent)
    statuses = ["error", "error", "success", "error", "timeout", "error", "error", "error"]
    for status in statuses:
        await w.due(s["id"])
        await w.tick()
        run = (await w.runs(s["id"]))[-1]
        # The app's words end with a period; an agent name may hold quotes.
        await w.end(run.id, status, "AI provider quota isn't left." if status != "success" else None)
        await w.end(run.id, status)  # the hook runs again (a retry): counted once
    after = await w.get(s["id"])
    # error, error, success (reset), then five failures in a row → paused.
    assert len(await w.runs(s["id"])) == 8
    assert (after.is_active, after.paused_reason, after.consecutive_failures) == (False, "failures", 5)
    assert after.next_run_at is None and "quota" in after.paused_detail
    notes = await w.notices()
    assert len(notes) == 1 and "paused after 5 failed runs" in notes[0].title
    # Plain text, one period: "Last error: AI provider quota isn't left. Fix the cause…"
    assert "isn't left. Fix the cause" in notes[0].body and ".." not in notes[0].body and "&#" not in notes[0].body
    await w.due(s["id"])  # paused: never handed out
    assert await w.tick() == 0

    # Resumed: a fresh start.
    r = await w.client.patch(f"/api/v1/agents/{agent}/schedules/{s['id']}/toggle", json={"is_active": True})
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert (data["is_active"], data["paused_reason"], data["consecutive_failures"]) == (True, None, 0)


async def test_a_run_made_under_a_scheduled_run_does_not_count(w):
    from app.models.run import Run
    from app.workers import schedule_runner
    agent = await w.agent()
    s = await w.schedule(agent)
    await w.due(s["id"])
    await w.tick()
    [run] = await w.runs(s["id"])
    async with w.factory() as db:
        db.add(Run(id=(child := str(uuid.uuid4())), agent_id=agent, user_id=w.users[0].id, task="c",
                   status="error", schedule_id=s["id"], parent_run_id=run.id, depth=1))
        await db.commit()
    await schedule_runner.on_run_ended(child)
    assert (await w.get(s["id"])).consecutive_failures == 0


async def test_a_schedule_of_someone_who_lost_the_agent_pauses_instead_of_running(w):
    org = await w.org(0, [1])
    agent = await w.agent(owner=0, org_id=org)
    await w.assign(org, agent, 1)
    w.as_user(1)
    s = await w.schedule(agent)
    # The member loses the agent (unassigned), with no other change.
    from app.models.agent_assignment import AgentAssignment
    async with w.factory() as db:
        await db.execute(delete(AgentAssignment).where(AgentAssignment.agent_id == agent))
        await db.commit()
    await w.due(s["id"])
    assert await w.tick() == 0
    after = await w.get(s["id"])
    assert (after.is_active, after.paused_reason) == (False, "access_lost")
    assert await w.runs(s["id"]) == [] and len(await w.notices(1)) == 1
    # They can't resume it either.
    r = await w.client.patch(f"/api/v1/agents/{agent}/schedules/{s['id']}/toggle", json={"is_active": True})
    assert r.status_code in (403, 404)


async def test_leaving_or_being_removed_from_the_organization_stops_your_schedules_on_its_agents(w):
    org = await w.org(0, [1, 2])
    agent = await w.agent(owner=0, org_id=org)
    personal = await w.agent(owner=1)
    for u in (1, 2):
        await w.assign(org, agent, u)
    w.as_user(1)
    removed = await w.schedule(agent)
    own = await w.schedule(personal)
    w.as_user(2)
    leaving = await w.schedule(agent)

    w.as_user(0)
    assert (await w.client.delete(f"/api/v1/orgs/members/{w.users[1].id}")).status_code == 204
    w.as_user(2)
    assert (await w.client.post("/api/v1/orgs/leave")).status_code == 200
    for sid in (removed["id"], leaving["id"]):
        s = await w.get(sid)
        assert (s.is_active, s.paused_reason, s.next_run_at) == (False, "access_lost", None)
    assert (await w.get(own["id"])).is_active  # their own agent's schedule goes on


# ── The API ──────────────────────────────────────────────────


async def test_the_organizations_owner_sees_pauses_and_deletes_members_schedules_but_runs_none(w):
    org = await w.org(0, [1])
    agent = await w.agent(owner=0, org_id=org)
    await w.assign(org, agent, 1)
    w.as_user(1)
    theirs = await w.schedule(agent)
    w.as_user(0)
    mine = await w.schedule(agent)
    base = f"/api/v1/agents/{agent}/schedules"
    listed = (await w.client.get(base)).json()["data"]
    assert {s["id"] for s in listed} == {theirs["id"], mine["id"]}
    assert {s["user_id"] for s in listed} == {w.users[0].id, w.users[1].id}
    # Pause theirs: yes. Resume or edit it (it runs as them): no.
    r = await w.client.patch(f"{base}/{theirs['id']}/toggle", json={"is_active": False})
    assert r.status_code == 200 and r.json()["data"]["is_active"] is False
    r = await w.client.patch(f"{base}/{theirs['id']}/toggle", json={"is_active": True})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "NOT_YOUR_SCHEDULE"
    assert (await w.client.put(f"{base}/{theirs['id']}", json={"task_description": "mine now"})).status_code == 404
    assert (await w.client.delete(f"{base}/{theirs['id']}")).status_code == 204
    # A member sees only their own.
    w.as_user(1)
    assert [s["id"] for s in (await w.client.get(base)).json()["data"]] == []


async def test_pause_and_resume_say_which_and_repeating_it_changes_nothing(w):
    agent = await w.agent()
    s = await w.schedule(agent)
    url = f"/api/v1/agents/{agent}/schedules/{s['id']}/toggle"
    for _ in range(2):
        r = await w.client.patch(url, json={"is_active": False})
        assert r.json()["data"]["is_active"] is False and r.json()["data"]["next_run_at"] is None
    for _ in range(2):
        r = await w.client.patch(url, json={"is_active": True})
        assert r.json()["data"]["is_active"] is True and r.json()["data"]["next_run_at"]
    # Older clients: no body flips.
    assert (await w.client.patch(url)).json()["data"]["is_active"] is False


async def test_how_many_schedules_one_may_have(w, monkeypatch):
    from app.api.v1 import schedules as schedules_api
    agent = await w.agent()
    made = await asyncio.gather(*(w.client.post(f"/api/v1/agents/{agent}/schedules", json={
        "cron_expression": "0 9 * * *", "task_description": f"t{i}"}) for i in range(8)))
    assert sorted(r.status_code for r in made) == [201] * 5 + [400] * 3  # 5 per agent, even all at once
    monkeypatch.setattr(schedules_api, "_MAX_SCHEDULES_PER_USER", 6)
    other = await w.agent()
    await w.schedule(other)
    r = await w.client.post(f"/api/v1/agents/{other}/schedules", json={
        "cron_expression": "0 9 * * *", "task_description": "x"})
    assert r.status_code == 400 and "per account" in r.json()["detail"]["message"]


async def test_writes_are_rate_limited_per_user(w, monkeypatch):
    from app.api.v1 import schedules as schedules_api
    keys: list[str] = []

    async def counting(key, **_kw):
        keys.append(key)
    monkeypatch.setattr(schedules_api, "check_rate_limit", counting)
    agent = await w.agent()
    s = await w.schedule(agent)
    base = f"/api/v1/agents/{agent}/schedules/{s['id']}"
    await w.client.put(base, json={"task_description": "again"})
    await w.client.patch(f"{base}/toggle", json={"is_active": False})
    await w.client.delete(base)
    assert keys == [f"rl:schedule_write:{w.users[0].id}"] * 4


async def test_someone_elses_schedule_is_not_found(w):
    agent = await w.agent()
    s = await w.schedule(agent)
    w.as_user(1)
    url = f"/api/v1/agents/{agent}/schedules/{s['id']}"
    assert (await w.client.put(url, json={"task_description": "x"})).status_code == 404
    assert (await w.client.patch(f"{url}/toggle", json={"is_active": False})).status_code == 404
    assert (await w.client.delete(url)).status_code == 404
    assert (await w.client.get(f"/api/v1/agents/{agent}/schedules")).status_code == 404


# ── SC1: on time, and never silently ────────────────────────


async def _skips(w, user: int = 0) -> list[Any]:
    from app.models.notification import Notification
    async with w.factory() as db:
        return list((await db.execute(select(Notification).where(
            Notification.user_id == w.users[user].id, Notification.event == "schedule_skipped"))).scalars())


async def test_a_daily_schedule_more_than_an_hour_late_waits_for_its_next_time(w):
    agent = await w.agent()
    s = await w.schedule(agent, "0 9 * * *")
    await w.due(s["id"], minutes_ago=61)
    assert await w.tick() == 0
    after = await w.get(s["id"])
    assert (after.last_skip_reason, after.skipped_count) == ("late", 1) and await w.runs(s["id"]) == []
    assert after.next_run_at > datetime.now(timezone.utc)
    [note] = await _skips(w)
    assert "didn't run" in note.title and "couldn't start in time" in note.body
    # Up to an hour late: it runs.
    await w.due(s["id"], minutes_ago=55)
    assert await w.tick() == 1


async def test_an_hourly_schedule_may_be_half_an_hour_late(w):
    agent = await w.agent()
    s = await w.schedule(agent, "0 * * * *")
    await w.due(s["id"], minutes_ago=31)
    assert await w.tick() == 0 and (await w.get(s["id"])).last_skip_reason == "late"
    await w.due(s["id"], minutes_ago=29)
    assert await w.tick() == 1


async def test_a_streak_of_skips_is_told_once_and_a_run_ends_it(w):
    from app.models.user import User
    agent = await w.agent()
    s = await w.schedule(agent)
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[0].id).values(credits=0))
        await db.commit()
    for _ in range(3):
        await w.due(s["id"])
        assert await w.tick() == 0
    after = await w.get(s["id"])
    assert (after.last_skip_reason, after.skipped_count) == ("credits", 3)
    assert len(await _skips(w)) == 1  # one streak, one notice
    # Credits again: it runs, and the next streak is told about too.
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[0].id).values(credits=500))
        await db.commit()
    await w.due(s["id"])
    assert await w.tick() == 1
    [run] = await w.runs(s["id"])
    await w.end(run.id, "success")
    await w.due(s["id"], minutes_ago=90)
    await w.tick()
    assert len(await _skips(w)) == 2


async def test_all_runs_at_once_in_use_waits_a_little_then_skips(w):
    from app.core.llm_router import get_concurrent_limit
    from app.models.run import Run
    agent = await w.agent()
    busy = await w.agent()
    s = await w.schedule(agent, "0 * * * *")  # hourly: may be 30 minutes late
    async with w.factory() as db:
        db.add_all([Run(agent_id=busy, user_id=w.users[0].id, task="busy", status="running")
                    for _ in range(get_concurrent_limit("pro"))])
        await db.commit()
    await w.due(s["id"], minutes_ago=2)
    assert await w.tick() == 0
    after = await w.get(s["id"])
    # Still due: tried again next minute (a run may end), nothing recorded yet.
    assert after.next_run_at < datetime.now(timezone.utc) and after.skipped_count == 0
    await w.due(s["id"], minutes_ago=29, )
    assert await w.tick() == 0
    after = await w.get(s["id"])
    assert (after.last_skip_reason, after.skipped_count) == ("concurrency", 1)
    assert after.next_run_at > datetime.now(timezone.utc)


async def test_a_tick_goes_through_every_due_schedule_in_batches_and_one_broken_one_stops_none(w, monkeypatch):
    from app.models.agent_schedule import AgentSchedule
    from app.workers import schedule_runner
    monkeypatch.setattr(schedule_runner, "BATCH", 3)
    ids = []
    for _ in range(4):
        agent = await w.agent()
        for _ in range(2):
            ids.append((await w.schedule(agent))["id"])
    for sid in ids:
        await w.due(sid)
    async with w.factory() as db:  # one with a time zone that no longer exists
        await db.execute(update(AgentSchedule).where(AgentSchedule.id == ids[0]).values(timezone="Gone/Zone"))
        await db.commit()
    assert await w.tick() == 7
    for sid in ids[1:]:
        assert len(await w.runs(sid)) == 1
    assert await w.runs(ids[0]) == []



# ── SC2: seeing what it does ─────────────────────────────────


async def test_the_preview_gives_the_next_three_times_in_the_schedules_time_zone(w):
    agent = await w.agent()
    url = f"/api/v1/agents/{agent}/schedules/preview"
    r = await w.client.post(url, json={"cron_expression": "0 9 * * 1-5", "timezone": "Asia/Ho_Chi_Minh",
                                       "task_description": "brief me"})
    assert r.status_code == 200, r.text
    runs = r.json()["data"]["next_runs"]
    assert len(runs) == 3
    for t in runs:
        local, utc = datetime.fromisoformat(t["local"]), datetime.fromisoformat(t["utc"])
        assert (local.hour, local.minute, local.weekday() < 5) == (9, 0, True)
        assert local.utcoffset() == timedelta(hours=7) and utc == local and utc.hour == 2
    assert r.json()["data"]["task"] == "brief me"
    # Checked as when saved.
    bad = await w.client.post(url, json={"cron_expression": "0,1 * * * *", "timezone": "UTC"})
    assert bad.status_code == 422
    assert (await w.client.post(url, json={"cron_expression": "0 9 * * *", "timezone": "Mars/Base"})).status_code == 422
    w.as_user(1)
    assert (await w.client.post(url, json={"cron_expression": "0 9 * * *", "timezone": "UTC"})).status_code == 404


async def test_run_now_is_an_ordinary_run_of_yours_counted_as_the_schedules(w):
    agent = await w.agent()
    s = await w.schedule(agent, name="Morning")
    before = (await w.get(s["id"])).next_run_at
    r = await w.client.post(f"/api/v1/agents/{agent}/schedules/{s['id']}/run")
    assert r.status_code == 201, r.text
    [run] = await w.runs(s["id"])
    assert run.id == r.json()["data"]["id"] and run.task == "do it" and run.user_id == w.users[0].id
    counted = await w.get(s["id"])
    assert w.enqueued == [run.id] and counted.next_run_at == before
    assert counted.total_runs == 1 and counted.last_run_at is not None
    await w.end(run.id, "success")
    after = await w.get(s["id"])
    assert (after.last_run_id, after.last_status) == (run.id, "success")
    # Listed under the schedule; not someone else's to run.
    listed = (await w.client.get(f"/api/v1/runs?schedule_id={s['id']}")).json()["data"]
    assert [x["id"] for x in listed] == [run.id]
    w.as_user(1)
    assert (await w.client.post(f"/api/v1/agents/{agent}/schedules/{s['id']}/run")).status_code == 404
    assert (await w.client.get(f"/api/v1/runs?schedule_id={s['id']}")).json()["data"] == []


async def test_a_member_s_schedule_can_not_be_run_by_the_organizations_owner(w):
    org = await w.org(0, [1])
    agent = await w.agent(owner=0, org_id=org)
    await w.assign(org, agent, 1)
    w.as_user(1)
    theirs = await w.schedule(agent)
    w.as_user(0)
    assert (await w.client.post(f"/api/v1/agents/{agent}/schedules/{theirs['id']}/run")).status_code == 404
    listed = (await w.client.get(f"/api/v1/agents/{agent}/schedules")).json()["data"]
    assert [x["owner_name"] for x in listed] == ["u1"]


async def test_a_schedule_has_a_name_that_can_be_changed_or_cleared(w):
    agent = await w.agent()
    s = await w.schedule(agent, name="  Morning briefing  ")
    assert s["name"] == "Morning briefing"
    url = f"/api/v1/agents/{agent}/schedules/{s['id']}"
    assert (await w.client.put(url, json={"name": "Evening"})).json()["data"]["name"] == "Evening"
    assert (await w.client.put(url, json={"name": "   "})).json()["data"]["name"] is None
    assert (await w.client.put(url, json={"name": "x" * 101})).status_code == 422



# ── SC3: the task a run gets, and the result sent on ─────────


def test_variables_are_filled_in_the_schedules_time_zone():
    from app.workers.schedule_runner import render_task
    at = datetime(2026, 10, 13, 23, 30, tzinfo=timezone.utc)  # Wednesday 06:30 in Ho Chi Minh City
    last = datetime(2026, 10, 12, 20, 0, tzinfo=timezone.utc)
    task = "News for {{date}} ({{ weekday }}) at {{time}}, since {{last_run_date}}; keep {{other}} and {date}"
    assert render_task(task, "Asia/Ho_Chi_Minh", at, last) == \
        "News for 2026-10-14 (Wednesday) at 06:30, since 2026-10-13; keep {{other}} and {date}"
    assert render_task("{{date}} {{last_run_date}}", "UTC", at, None) == "2026-10-13 never"


async def test_a_scheduled_run_gets_its_task_with_the_variables_filled_in(w):
    agent = await w.agent()
    s = await w.schedule(agent, timezone="Asia/Ho_Chi_Minh", task_description="Report for {{date}} since {{last_run_date}}")
    await w.due(s["id"])
    await w.tick()
    [first] = await w.runs(s["id"])
    today = datetime.now(timezone.utc).astimezone(__import__("zoneinfo").ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%Y-%m-%d")
    assert first.task == f"Report for {today} since never"
    await w.end(first.id, "success")
    # The preview of an existing schedule knows its last success too.
    r = await w.client.post(f"/api/v1/agents/{agent}/schedules/preview", json={
        "cron_expression": "0 9 * * *", "timezone": "Asia/Ho_Chi_Minh",
        "task_description": "since {{last_run_date}}", "schedule_id": s["id"]})
    assert r.json()["data"]["task"] == f"since {today}"
    r = await w.client.post(f"/api/v1/agents/{agent}/schedules/{s['id']}/run")
    assert (await w.runs(s["id"]))[-1].task == f"Report for {today} since {today}"


async def _emailed(w, monkeypatch) -> list[tuple[str, str, str]]:
    from app.utils import email
    sent: list[tuple[str, str, str]] = []

    async def capture(to, subject, html):
        sent.append((to, subject, html))
    monkeypatch.setattr(email, "send_email", capture)
    return sent


async def _drain(w) -> None:
    from app.workers import schedule_runner
    while w.deliveries:
        await schedule_runner.deliver_result(w.deliveries.pop(0))


async def test_the_result_is_emailed_to_the_schedules_maker_escaped(w, monkeypatch):
    from app.models.run import Run
    sent = await _emailed(w, monkeypatch)
    agent = await w.agent()
    s = await w.schedule(agent, name="Brief <b>", deliver="email")
    await w.due(s["id"])
    await w.tick()
    [run] = await w.runs(s["id"])
    async with w.factory() as db:
        await db.execute(update(Run).where(Run.id == run.id).values(result="Hello <script>x</script>" + "a" * 9000))
        await db.commit()
    await w.end(run.id, "success")
    await w.end(run.id, "success")  # the hook again: one email
    await _drain(w)
    [(to, subject, html)] = sent
    assert to == w.users[0].email and subject == "Brief <b>: done"
    assert "<h2>Brief &lt;b&gt;</h2>" in html
    assert "<script>" not in html and "&lt;script&gt;" in html and "Shortened" in html and f"/runs/{run.id}" in html


async def test_failures_only_and_the_switches_that_stop_an_email(w, monkeypatch):
    from app.models.user import User
    from app.workers import schedule_runner
    sent = await _emailed(w, monkeypatch)
    agent = await w.agent()
    s = await w.schedule(agent, deliver="email", deliver_on="failure")
    for status in ("success", "error"):
        await w.due(s["id"])
        await w.tick()
        await w.end((await w.runs(s["id"]))[-1].id, status, "boom" if status == "error" else None)
    await _drain(w)
    # The success sent nothing; the failure one email.
    assert len(sent) == 1 and sent[0][1].endswith(": failed")
    # Emails switched off for the account: none.
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[0].id).values(email_notifications=False))
        await db.commit()
    await w.due(s["id"])
    await w.tick()
    await w.end((await w.runs(s["id"]))[-1].id, "error", "boom")
    await _drain(w)
    assert len(sent) == 1
    # A daily limit per person.
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[0].id).values(email_notifications=True))
        await db.commit()
    monkeypatch.setattr(schedule_runner, "EMAILS_PER_DAY", 2)
    for _ in range(3):
        await w.due(s["id"])
        await w.tick()
        await w.end((await w.runs(s["id"]))[-1].id, "error", "boom")
    await _drain(w)
    assert len(sent) == 2


async def test_in_app_schedules_send_no_email_and_bad_delivery_values_are_refused(w, monkeypatch):
    sent = await _emailed(w, monkeypatch)
    agent = await w.agent()
    s = await w.schedule(agent)
    await w.due(s["id"])
    await w.tick()
    await w.end((await w.runs(s["id"]))[0].id, "success")
    assert w.deliveries == [] and sent == []
    url = f"/api/v1/agents/{agent}/schedules"
    assert (await w.client.post(url, json={"cron_expression": "0 9 * * *", "task_description": "x",
                                           "deliver": "sms"})).status_code == 422
    # A null for a required field changes nothing (it used to fail with 500).
    r = await w.client.put(f"{url}/{s['id']}", json={"cron_expression": None, "deliver": None})
    assert r.status_code == 200 and r.json()["data"]["cron_expression"] == "0 9 * * *"
