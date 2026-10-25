"""Runs — what the new screens stand on (docs/RUNS_UI_PLAN.md), on real
Postgres: where each run came from, finding runs by what was asked, a step's
run shown under its parent, a chat turn's conversation, and which runs can be
run again. Skipped unless TEST_PG_URL."""

from __future__ import annotations

import pytest

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(autouse=True)
def no_rate_limits(w):
    """No rate limiter (Redis)."""
    from app.core import rate_limit
    app = w.client._transport.app
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None


async def _runs(w: World, owner: int = 0) -> dict[str, str]:
    """One run of each source on one agent of *owner*: {source: run id}."""
    from app.models.agent_schedule import AgentSchedule
    from app.models.batch_run import BatchRun
    from app.models.chat import ChatMessage, ChatSession
    from app.models.run import Run
    aid = await w.agent(owner)
    uid = w.users[owner].id
    out: dict[str, str] = {}
    async with w.factory() as db:
        sched = AgentSchedule(agent_id=aid, user_id=uid, cron_expression="0 9 * * *", task_description="Daily digest")
        batch = BatchRun(agent_id=aid, user_id=uid)
        db.add_all([sched, batch])
        await db.flush()

        def run(key: str, task: str, status: str = "success", **kw) -> Run:
            r = Run(agent_id=aid, user_id=uid, task=task, status=status, **kw)
            db.add(r)
            return r
        runs = {
            "manual": run("manual", "Summarize the refund policy", status="error"),
            "schedule": run("schedule", "Daily digest of tickets", schedule_id=sched.id),
            "batch": run("batch", "Translate row 1", batch_id=batch.id),
            "widget": run("widget", "Do you ship to Canada?", origin="widget", status="error"),
            "webhook": run("webhook", "New order 1042", origin="webhook"),
            "api": run("api", "Called over MCP", origin="mcp"),
            "eval": run("eval", "Eval case", origin="eval", status="error"),
            "chat": run("chat", "How do I export my notes?", status="error"),
        }
        await db.flush()
        runs["step"] = run("step", "Step 1 of the summary", parent_run_id=runs["manual"].id, status="error")
        session = ChatSession(agent_id=aid, user_id=uid)
        db.add(session)
        await db.flush()
        db.add(ChatMessage(session_id=session.id, sequence=1, role="user", content="How do I export my notes?"))
        db.add(ChatMessage(session_id=session.id, sequence=2, role="assistant", content="…", run_id=runs["chat"].id))
        # a widget visitor's question is a conversation too — still "widget"
        visitor = ChatSession(agent_id=aid, user_id=uid)
        db.add(visitor)
        await db.flush()
        db.add(ChatMessage(session_id=visitor.id, sequence=2, role="assistant", content="…", run_id=runs["widget"].id))
        await db.commit()
        out = {k: r.id for k, r in runs.items()}
        out["_session"] = session.id
        out["_agent"] = aid
    return out


async def _list(w: World, **params) -> dict:
    r = await w.client.get("/api/v1/runs", params={"limit": 100, **params})
    assert r.status_code == 200, r.text
    return r.json()


async def test_every_run_says_where_it_came_from(w):
    ids = await _runs(w)
    w.as_user(0)
    body = await _list(w)
    by_id = {d["id"]: d for d in body["data"]}
    for source in ("manual", "schedule", "batch", "widget", "webhook", "api", "chat"):
        assert by_id[ids[source]]["source"] == source, source
    # a chat turn knows its conversation; others don't have one
    assert by_id[ids["chat"]]["session_id"] == ids["_session"]
    assert by_id[ids["manual"]]["session_id"] is None
    # an eval's case and a step's run aren't in the list by default
    assert ids["eval"] not in by_id and ids["step"] not in by_id
    assert body["meta"]["total"] == 7 and sum(body["meta"]["counts"].values()) == 7


async def test_a_steps_run_is_found_by_its_source_and_names_its_parent(w):
    ids = await _runs(w)
    w.as_user(0)
    body = await _list(w, source="step")
    assert [d["id"] for d in body["data"]] == [ids["step"]]
    assert body["data"][0]["parent_run_id"] == ids["manual"]
    assert body["meta"]["counts"] == {"error": 1}


async def test_each_source_filters_the_list_and_its_counts(w):
    ids = await _runs(w)
    w.as_user(0)
    for source in ("manual", "schedule", "batch", "widget", "webhook", "api", "chat"):
        body = await _list(w, source=source)
        assert [d["id"] for d in body["data"]] == [ids[source]], source
        assert sum(body["meta"]["counts"].values()) == 1
    assert (await w.client.get("/api/v1/runs", params={"source": "eval"})).status_code == 422
    assert (await w.client.get("/api/v1/runs", params={"source": "nope"})).status_code == 422


async def test_runs_are_found_by_what_was_asked(w):
    ids = await _runs(w)
    w.as_user(0)
    body = await _list(w, q="  EXPORT my ")
    assert [d["id"] for d in body["data"]] == [ids["chat"]]
    assert body["meta"]["counts"] == {"error": 1}
    # LIKE wildcards are text, not patterns
    assert (await _list(w, q="%"))["data"] == []
    assert (await _list(w, q="_"))["data"] == []
    # with other filters
    assert [d["id"] for d in (await _list(w, q="digest", source="schedule"))["data"]] == [ids["schedule"]]
    assert (await _list(w, q="digest", source="batch"))["data"] == []
    assert (await w.client.get("/api/v1/runs", params={"q": "x" * 201})).status_code == 422


async def test_someone_elses_runs_stay_theirs_whatever_the_search(w):
    await _runs(w, owner=1)
    w.as_user(0)
    assert (await _list(w))["data"] == []
    assert (await _list(w, q="refund"))["data"] == []
    assert (await _list(w, source="chat"))["data"] == []


async def test_a_runs_page_says_where_it_came_from(w):
    ids = await _runs(w)
    w.as_user(0)
    chat = (await w.client.get(f"/api/v1/runs/{ids['chat']}")).json()["data"]
    assert (chat["source"], chat["session_id"]) == ("chat", ids["_session"])
    step = (await w.client.get(f"/api/v1/runs/{ids['step']}")).json()["data"]
    assert (step["source"], step["parent_run_id"]) == ("step", ids["manual"])
    batch = (await w.client.get(f"/api/v1/runs/{ids['batch']}")).json()["data"]
    assert batch["source"] == "batch" and batch["batch_id"]


@pytest.mark.parametrize("source", ["step", "chat", "eval", "widget"])
async def test_a_run_that_cant_stand_alone_isnt_run_again(w, source, monkeypatch):
    ids = await _runs(w)
    w.as_user(0)
    r = await w.client.post(f"/api/v1/runs/{ids[source]}/rerun")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "RUN_NOT_ON_ITS_OWN"
    from app.models.run import Run
    from sqlalchemy import func, select
    async with w.factory() as db:
        n = (await db.execute(select(func.count()).select_from(Run).where(Run.agent_id == ids["_agent"]))).scalar_one()
        assert n == 9  # nothing new


async def test_a_failed_run_you_started_is_run_again(w, monkeypatch):
    from app.api.v1 import runs as runs_api
    started: list[str] = []

    async def fake_create(agent_id, task, user, db, **_kw):
        started.append(task)
        from app.models.run import Run
        r = Run(agent_id=agent_id, user_id=user.id, task=task, status="pending")
        db.add(r)
        await db.commit()
        await db.refresh(r)
        return r
    monkeypatch.setattr(runs_api, "_preflight_and_create_run", fake_create)
    ids = await _runs(w)
    w.as_user(0)
    r = await w.client.post(f"/api/v1/runs/{ids['manual']}/rerun")
    assert r.status_code == 201, r.text
    assert started == ["Summarize the refund policy"]


async def test_a_runs_page_says_how_long_it_waited_for_approval(w):
    from datetime import datetime, timedelta, timezone

    from app.models.approval_request import ApprovalRequest
    ids = await _runs(w)
    now = datetime.now(timezone.utc)
    async with w.factory() as db:
        common = {"run_id": ids["manual"], "user_id": w.users[0].id, "agent_id": ids["_agent"], "tool_input": {}}
        # decided two hours after it was asked
        db.add(ApprovalRequest(**common, step=1, tool_name="send_email", status="approved",
                               created_at=now - timedelta(hours=3), decided_at=now - timedelta(hours=1)))
        # never decided, asked an hour ago with a 5-minute timeout: 5 minutes
        db.add(ApprovalRequest(**common, step=2, tool_name="delete_row", status="pending", timeout_seconds=300,
                               created_at=now - timedelta(hours=1)))
        await db.commit()
    w.as_user(0)
    d = (await w.client.get(f"/api/v1/runs/{ids['manual']}")).json()["data"]
    assert abs(d["waited_ms"] - (2 * 3600 + 300) * 1000) < 2000
    other = (await w.client.get(f"/api/v1/runs/{ids['chat']}")).json()["data"]
    assert other["waited_ms"] == 0
