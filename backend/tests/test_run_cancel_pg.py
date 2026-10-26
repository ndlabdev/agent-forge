"""Stopping a run, waiting for one, and the Developer API's spec
(docs/DEVELOPERS_PLAN.md G1, G2, G3, G7), on real Postgres. Skipped unless
TEST_PG_URL."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from sqlalchemy import select, update

from tests.test_pipeline_exec_pg import PG_URL, ok, p  # noqa: F401 — fixtures
from tests.test_webhooks_pg import World, endpoint, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture()
def flags(monkeypatch):
    """Redis's stop flags, in memory."""
    from app.core import run_cancel
    stopped: set[str] = set()

    async def request(run_id: str) -> None:
        stopped.add(run_id)

    async def requested(run_id: str, parent_run_id: str | None = None) -> bool:
        return run_id in stopped or (parent_run_id is not None and parent_run_id in stopped)
    monkeypatch.setattr(run_cancel, "request", request)
    monkeypatch.setattr(run_cancel, "requested", requested)
    return stopped


async def _run(w: World, aid: str, who: int = 0, **values: Any) -> str:
    from app.models.run import Run
    async with w.factory() as db:
        run = Run(agent_id=aid, user_id=w.users[who].id, task="t", **values)
        db.add(run)
        await db.commit()
        return run.id


async def _get(w: World, run_id: str) -> Any:
    from app.models.run import Run
    async with w.factory() as db:
        return (await db.execute(select(Run).where(Run.id == run_id))).scalar_one()


# ── Stopping a run (G1) ─────────────────────────────────────


async def test_a_run_not_started_stops_at_once_and_only_once(w, flags):
    aid = await w.agent(0)
    rid = await _run(w, aid)
    w.as_user(0)
    r = await w.client.post(f"/api/v1/runs/{rid}/cancel")
    assert r.status_code == 200 and r.json()["data"]["status"] == "cancelled"
    run = await _get(w, rid)
    assert (run.status, run.error_message) == ("cancelled", "Stopped") and run.completed_at
    r = await w.client.post(f"/api/v1/runs/{rid}/cancel")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "RUN_FINISHED"
    assert flags == set()


async def test_a_webhook_that_asked_for_cancelled_hears_a_run_stopped_before_it_started(w, flags, endpoint):
    aid = await w.agent(0)
    w.as_user(0)
    await w.enable(aid, callback_url=endpoint.url("hook.test"), events=["cancelled"])
    rid = await _run(w, aid)
    r = await w.client.post(f"/api/v1/runs/{rid}/cancel")
    assert r.status_code == 200
    [delivery] = await w.deliveries(aid)
    assert (delivery.run_id, delivery.event) == (rid, "run.cancelled")


async def test_a_working_run_is_asked_to_stop_after_its_step(w, flags):
    aid = await w.agent(0)
    rid = await _run(w, aid, status="running")
    w.as_user(0)
    r = await w.client.post(f"/api/v1/runs/{rid}/cancel")
    assert r.status_code == 202 and r.json()["data"]["status"] == "stopping"
    assert flags == {rid} and (await _get(w, rid)).status == "running"


async def test_a_run_waiting_for_approval_stops_gives_its_credits_back_and_asks_no_more(w, flags):
    from app.models.approval_request import ApprovalRequest
    from app.models.credit_transaction import CreditTransaction
    from app.models.user import User
    aid = await w.agent(0)
    rid = await _run(w, aid, status="waiting_approval", resume_state={"pending": {}})
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[0].id).values(credits=95))
        db.add(CreditTransaction(user_id=w.users[0].id, type="reservation", amount=-5, balance_after=95, run_id=rid))
        db.add(ApprovalRequest(run_id=rid, agent_id=aid, user_id=w.users[0].id, step=1, tool_name="email_send",
                               tool_input={}, status="pending"))
        await db.commit()
    w.as_user(0)
    r = await w.client.post(f"/api/v1/runs/{rid}/cancel")
    assert r.status_code == 200, r.text
    async with w.factory() as db:
        assert (await db.execute(select(User.credits).where(User.id == w.users[0].id))).scalar_one() == 100
        assert (await db.execute(select(ApprovalRequest.status).where(ApprovalRequest.run_id == rid))).scalar_one() == "expired"
    run = await _get(w, rid)
    assert run.status == "cancelled" and run.resume_state is None


async def test_only_your_own_runs_and_not_a_step(w, flags):
    aid = await w.agent(0)
    rid = await _run(w, aid)
    child = await _run(w, aid, parent_run_id=rid)
    w.as_user(1)
    assert (await w.client.post(f"/api/v1/runs/{rid}/cancel")).status_code == 404
    w.as_user(0)
    r = await w.client.post(f"/api/v1/runs/{child}/cancel")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "RUN_IS_A_STEP"
    assert (await _get(w, rid)).status == "pending"


async def test_the_engine_stops_before_its_next_step_and_charges_nothing(p, flags, monkeypatch):
    from app.config import get_settings
    from app.models.run import Run
    from app.models.user import User
    monkeypatch.setattr(get_settings(), "FAKE_LLM_ENABLED", True)
    monkeypatch.setattr(get_settings(), "FAKE_LLM_LATENCY_MS", 0)
    agent_id = await p.agent("plain", model_preference="loadtest-fake")
    async with p.factory() as db:
        run = Run(agent_id=agent_id, user_id=p.user.id, task="hi")
        db.add(run)
        await db.commit()
        before = (await db.execute(select(User.credits).where(User.id == p.user.id))).scalar_one()
    flags.add(run.id)
    await p.execute(run.id)
    run = await p.get(run.id)
    assert (run.status, run.error_message, run.credits_used or 0) == ("cancelled", "Stopped", 0)
    async with p.factory() as db:
        assert (await db.execute(select(User.credits).where(User.id == p.user.id))).scalar_one() == before
    assert p.events[run.id][-1] == ("done", {"status": "cancelled", "result": "Stopped"})


async def test_a_run_stopped_after_it_worked_is_charged_as_a_finished_one(p, flags, monkeypatch):
    from app.config import get_settings
    from app.core import run_cancel
    from app.core.engine import AgentEngine
    from app.models.credit_transaction import CreditTransaction
    from app.models.run import Run
    from app.models.user import User
    monkeypatch.setattr(get_settings(), "FAKE_LLM_ENABLED", True)
    agent_id = await p.agent("plain", model_preference="loadtest-fake")

    async def stopped_at_step_2(self: Any, **kw: Any) -> Any:
        raise run_cancel.RunCancelled(worked=True)
    monkeypatch.setattr(AgentEngine, "run", stopped_at_step_2)
    async with p.factory() as db:
        run = Run(agent_id=agent_id, user_id=p.user.id, task="hi")
        db.add(run)
        await db.commit()
        before = (await db.execute(select(User.credits).where(User.id == p.user.id))).scalar_one()
    await p.execute(run.id)
    run = await p.get(run.id)
    assert run.status == "cancelled" and run.credits_used > 0
    async with p.factory() as db:
        assert (await db.execute(select(User.credits).where(User.id == p.user.id))).scalar_one() == before - run.credits_used
        txn = (await db.execute(select(CreditTransaction).where(CreditTransaction.run_id == run.id))).scalar_one()
        assert (txn.type, txn.amount) == ("deduction", -run.credits_used)


async def test_a_multi_step_run_starts_no_further_step(p, flags):
    parent: dict = {}

    def first(task: str, n: int) -> dict:
        flags.add(parent["id"])  # stopped while its first step works
        return ok("alpha")
    await p.agent("a", first)
    await p.agent("b", lambda task, n: ok("beta"))
    parent["id"] = await p.start([p.step(1, "a"), p.step(2, "b")], "in")
    await p.execute(parent["id"])
    run = await p.get(parent["id"])
    assert (run.status, run.error_message) == ("cancelled", "Stopped")
    assert [c["task"] for c in p.calls] == ["in"]
    assert p.events[run.id][-1][1]["status"] == "cancelled"


async def _stop_in_db(factory: Any, run_id: str) -> None:
    """What POST /runs/{id}/cancel does to a run not started yet."""
    from app.models.run import Run
    async with factory() as db:
        await db.execute(update(Run).where(Run.id == run_id).values(status="cancelled", error_message="Stopped"))
        await db.commit()


async def test_a_run_stopped_while_the_worker_sets_it_up_doesnt_start_or_reserve(p, flags, monkeypatch):
    from app.config import get_settings
    from app.core import llm_router
    from app.models.credit_transaction import CreditTransaction
    from app.models.run import Run
    from app.models.user import User
    monkeypatch.setattr(get_settings(), "FAKE_LLM_ENABLED", True)
    monkeypatch.setattr(get_settings(), "FAKE_LLM_LATENCY_MS", 0)
    agent_id = await p.agent("plain", model_preference="loadtest-fake")
    async with p.factory() as db:
        run = Run(agent_id=agent_id, user_id=p.user.id, task="hi")
        db.add(run)
        await db.commit()
        before = (await db.execute(select(User.credits).where(User.id == p.user.id))).scalar_one()
    real_get_models = llm_router.get_models

    async def get_models(db: Any) -> Any:  # the worker loaded it as pending; then it is stopped
        await _stop_in_db(p.factory, run.id)
        return await real_get_models(db)
    monkeypatch.setattr(llm_router, "get_models", get_models)
    await p.execute(run.id)
    run = await p.get(run.id)
    assert (run.status, run.started_at) == ("cancelled", None)
    async with p.factory() as db:
        assert (await db.execute(select(User.credits).where(User.id == p.user.id))).scalar_one() == before
        assert not (await db.execute(select(CreditTransaction).where(CreditTransaction.run_id == run.id))).first()
    assert ("status_change", {"status": "running"}) not in p.events.get(run.id, [])


async def test_a_multi_step_run_stopped_before_it_starts_runs_no_step(p, flags, monkeypatch):
    from app.workers import pipeline_runner
    await p.agent("a", lambda task, n: ok("alpha"))
    rid = await p.start([p.step(1, "a")], "in")
    real_allowed = pipeline_runner._steps_allowed

    async def allowed(*a: Any) -> bool:
        await _stop_in_db(p.factory, rid)
        return await real_allowed(*a)
    monkeypatch.setattr(pipeline_runner, "_steps_allowed", allowed)
    await p.execute(rid)
    assert (await p.get(rid)).status == "cancelled"
    assert p.calls == []


# ── Waiting for the answer (G3) ─────────────────────────────


async def test_wait_answers_with_the_finished_run_or_says_it_is_still_working(w, flags):
    from app.core import rate_limit
    from app.models.run import Run
    w.client._transport.app.dependency_overrides[rate_limit.run_rate_limit] = lambda: None  # needs Redis
    aid = await w.agent(0)
    w.as_user(0)

    async def finish_soon() -> None:
        for _ in range(50):
            await asyncio.sleep(0.1)
            if w.enqueued:
                async with w.factory() as db:
                    await db.execute(update(Run).where(Run.id == w.enqueued[-1]).values(status="success", result="done"))
                    await db.commit()
                return
    helper = asyncio.create_task(finish_soon())
    started = asyncio.get_running_loop().time()
    r = await w.client.post(f"/api/v1/agents/{aid}/run", params={"wait": 10}, json={"task": "hi"})
    await helper
    assert r.status_code == 200, r.text
    assert asyncio.get_running_loop().time() - started < 5   # answered as soon as it ended
    assert (r.json()["data"]["status"], r.json()["data"]["result"]) == ("success", "done")
    r = await w.client.post(f"/api/v1/agents/{aid}/run", params={"wait": 1}, json={"task": "hi"})
    assert r.status_code == 202 and r.json()["data"]["status"] == "pending"
    r = await w.client.post(f"/api/v1/agents/{aid}/run", json={"task": "hi"})
    assert r.status_code == 201
    assert (await w.client.post(f"/api/v1/agents/{aid}/run", params={"wait": 121}, json={"task": "hi"})).status_code == 422


# ── The spec (G7) ────────────────────────────────────────────


async def test_the_spec_has_every_route_a_key_may_call_with_its_scopes_and_nothing_else(w):
    from app.api.v1.developer_docs import build_developer_spec, key_routes
    app = w.client._transport.app
    spec = build_developer_spec(app)
    ops = {(m.upper(), path): op for path, ms in spec["paths"].items() for m, op in ms.items()}
    routes = key_routes(app)
    assert set(routes) <= set(ops)
    assert ops[("POST", "/api/v1/runs/{run_id}/cancel")]["x-scopes"] == ["runs:create"]
    assert ops[("GET", "/api/v1/runs/{run_id}/trace")]["x-scopes"] == ["runs:read"]
    assert ops[("POST", "/api/v1/agents/{agent_id}/eval-suites/{suite_id}/run")]["x-scopes"] == ["evals:run"]
    assert ops[("POST", "/api/v1/webhooks/{token}/trigger")]["x-auth"] == "trigger-url"
    assert not any(path.startswith(("/api/v1/secrets", "/api/v1/admin")) for _, path in ops)
    assert {path for _, path in ops if path.startswith("/api/v1/billing")} == {"/api/v1/billing/transactions"}
    assert ops[("GET", "/api/v1/billing/transactions")]["x-scopes"] == ["usage:read"]
    assert ops[("POST", "/api/v1/approvals/{approval_id}/decide")]["x-scopes"] == ["approvals:write"]
    assert ops[("POST", "/api/v1/agents/{agent_id}/batch-runs")]["x-scopes"] == ["runs:create"]
    assert all(op.get("summary") for op in ops.values())
    assert spec["components"]["securitySchemes"]["ApiKey"]["name"] == "X-API-Key"


# ── More over API keys (G4, G5, G6) ─────────────────────────


@pytest.fixture()
def keys(w, monkeypatch):
    """Requests with X-API-Key go through the real key check; limiters open."""
    from app.api import deps
    from app.core import key_scope, rate_limit
    app = w.client._transport.app
    app.dependency_overrides.pop(deps.get_current_user_or_api_key, None)
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None
    monkeypatch.setattr(deps, "AsyncSessionFactory", w.factory)

    async def no_limit(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(rate_limit, "_check_api_key_rate_limit", no_limit)
    yield
    key_scope.bind(None)


async def _key(w: World, who: int, scopes: list[str], **extra: Any) -> str:
    w.as_user(who)
    r = await w.client.post("/api/v1/platform-keys", json={"name": "k", "scopes": scopes, **extra})
    assert r.status_code == 201, r.text
    return r.json()["data"]["plain_key"]


async def _as_key(w: World, key: str, method: str, url: str, **kw: Any) -> Any:
    from app.core import key_scope
    try:
        return await w.client.request(method, url, headers={"X-API-Key": key}, **kw)
    finally:
        key_scope.bind(None)


async def test_batches_over_a_key_only_of_its_agents(w, keys):
    from app.models.batch_run import BatchRun
    a, b = await w.agent(0), await w.agent(0)
    async with w.factory() as db:
        for aid in (a, b):
            db.add(BatchRun(agent_id=aid, user_id=w.users[0].id, total_count=1, status="completed"))
        await db.commit()
    key = await _key(w, 0, ["runs:read"], agent_ids=[a])
    r = await _as_key(w, key, "GET", "/api/v1/batch-runs")
    assert r.status_code == 200, r.text
    assert {x["agent_id"] for x in r.json()["data"]} == {a}
    async with w.factory() as db:
        other = (await db.execute(select(BatchRun.id).where(BatchRun.agent_id == b))).scalar_one()
    assert (await _as_key(w, key, "GET", f"/api/v1/batch-runs/{other}")).status_code == 404
    r = await _as_key(w, key, "POST", f"/api/v1/batch-runs/{other}/cancel")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "INSUFFICIENT_SCOPE"


async def test_approvals_over_a_key_need_their_scopes(w, keys):
    from app.models.approval_request import ApprovalRequest
    aid = await w.agent(0)
    rid = await _run(w, aid, status="waiting_approval")
    async with w.factory() as db:
        db.add(ApprovalRequest(run_id=rid, agent_id=aid, user_id=w.users[0].id, step=1, tool_name="email_send",
                               tool_input={}, status="pending"))
        await db.commit()
    reader = await _key(w, 0, ["approvals:read"])
    r = await _as_key(w, reader, "GET", "/api/v1/approvals")
    assert r.status_code == 200 and [x["run_id"] for x in r.json()["data"]] == [rid]
    approval_id = r.json()["data"][0]["id"]
    r = await _as_key(w, reader, "POST", f"/api/v1/approvals/{approval_id}/decide", json={"decision": "approved"})
    assert r.status_code == 403
    elsewhere = await _key(w, 0, ["approvals:read"], agent_ids=[await w.agent(0)])
    assert (await _as_key(w, elsewhere, "GET", "/api/v1/approvals")).json()["data"] == []


async def test_usage_over_a_key(w, keys):
    aid = await w.agent(0)
    key = await _key(w, 0, ["usage:read"])
    r = await _as_key(w, key, "GET", "/api/v1/analytics/report", params={"period": 7})
    assert r.status_code == 200, r.text
    r = await _as_key(w, key, "GET", "/api/v1/billing/transactions")
    assert r.status_code == 200 and r.json()["meta"]["balance"] == 500
    limited = await _key(w, 0, ["usage:read"], agent_ids=[aid])
    r = await _as_key(w, limited, "GET", "/api/v1/analytics/report", params={"period": 7})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "KEY_LIMITED_TO_AGENTS"
    assert (await _as_key(w, limited, "GET", "/api/v1/analytics/report",
                          params={"period": 7, "agent_id": aid})).status_code == 200
    org = await w.org(0, [])
    org_key = await _key(w, 0, ["usage:read"], org_id=org)
    r = await _as_key(w, org_key, "GET", "/api/v1/billing/transactions")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "PERSONAL_ONLY"
    no_scope = await _key(w, 0, ["runs:read"])
    assert (await _as_key(w, no_scope, "GET", "/api/v1/billing/transactions")).status_code == 403
