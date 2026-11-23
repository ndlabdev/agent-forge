"""Multi-agent fan-out / fan-in on real Postgres: a coordinator's delegate
calls of one turn run at the same time, their results come back in order,
and the tree's limits hold under that concurrency — child count and cost
(admitted under a lock per tree, running children's budgets reserved) and
time (each child's deadline leaves the coordinator time to answer).

Everything runs for real — the coordinator's run, the delegate tool, each
child's _execute (credits, status) — except the model: the load-test adapter,
routed per agent (the coordinator asks for sub-agents, a child "thinks" for
the seconds its prompt names). Skipped unless TEST_PG_URL.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import delete, select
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


class Tree:
    def __init__(self, factory, user) -> None:
        self.factory, self.user = factory, user
        self.fan_out: list[str] = []  # the agent ids the coordinator asks for, in one turn
        self.child_calls: list[tuple[str, float, float]] = []  # (prompt, start, end)

    async def agent(self, prompt: str, *, budget: float = 0.5, allowed: list[str] | None = None) -> str:
        from app.models.agent import Agent
        async with self.factory() as db:
            a = Agent(user_id=self.user.id, name=prompt.split(":")[0][:40], system_prompt=prompt,
                      model_preference="loadtest-fake", max_budget=budget,
                      collaboration_config={"enabled": True, "allowed_agent_ids": allowed} if allowed else None)
            db.add(a)
            await db.commit()
            return a.id

    async def run(self, agent_id: str) -> tuple[str, float]:
        from app.models.run import Run
        from app.workers import tasks
        async with self.factory() as db:
            r = Run(agent_id=agent_id, user_id=self.user.id, task="Research the three markets.")
            db.add(r)
            await db.commit()
        t0 = time.perf_counter()
        await tasks.agent_run._execute(r.id)
        return r.id, time.perf_counter() - t0

    async def runs(self, root_id: str) -> tuple[Any, list[Any]]:
        from app.models.run import Run
        async with self.factory() as db:
            root = await db.get(Run, root_id)
            children = (await db.execute(select(Run).where(Run.root_run_id == root_id))).scalars().all()
        # In the order the coordinator asked for them (they start at the same time).
        order = {agent_id: i for i, agent_id in enumerate(self.fan_out)}
        return root, sorted(children, key=lambda c: order[c.agent_id])


@pytest_asyncio.fixture()
async def tree(migrated, monkeypatch):
    from app.config import get_settings
    from app.core import database
    from app.core.providers.base import LLMResponse, ToolCall
    from app.core.providers.fake_adapter import FakeAdapter
    from app.models.user import User
    from app.workers import tasks

    engine = create_async_engine(PG_URL, pool_size=20)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        user = User(email=f"{uuid.uuid4().hex[:10]}@fanout.test", name="u", tier="pro", credits=1000,
                    is_active=True, is_verified=True)
        db.add(user)
        await db.commit()
    t = Tree(factory, user)

    settings = get_settings()
    monkeypatch.setattr(settings, "FAKE_LLM_ENABLED", True)
    monkeypatch.setattr(settings, "OTEL_EXPORTER_OTLP_ENDPOINT", "")
    monkeypatch.setattr(tasks.infra, "_get_session_factory", lambda: factory)
    monkeypatch.setattr(database, "AsyncSessionFactory", factory)  # what the delegate tool opens

    from app.core import checkpointer
    from tests.test_pipeline_exec_pg import FakeRedis  # leases for multi-step collaborators
    redis = FakeRedis()
    monkeypatch.setattr(tasks.infra, "_get_redis", lambda: asyncio.sleep(0, redis))
    monkeypatch.setattr(checkpointer, "dsn", lambda: PG_URL.replace("+asyncpg", ""))

    async def publish(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(tasks.infra, "_publish", publish)
    from app.core import run_cancel

    async def not_stopped(*_a: Any) -> bool:
        return False
    monkeypatch.setattr(run_cancel, "requested", not_stopped)
    for task in (tasks.store_run_memory_task, tasks.export_run_trace_task):
        monkeypatch.setattr(task, "delay", lambda *_a, **_kw: None)

    async def model(self, model: str, system_prompt: str, messages: list[dict], tools=None, **_kw) -> LLMResponse:
        if "coordinator reads notes" in system_prompt and len(messages) == 3:  # after fan-in: read the notes
            return LLMResponse(text="", tool_calls=[ToolCall(id="r", name="read_shared_state", input={})],
                               stop_reason="tool_use", input_tokens=10, output_tokens=5)
        if "writes" in system_prompt and len(messages) == 1:  # a child leaves a note first
            name = system_prompt.split()[1]
            return LLMResponse(text="", tool_calls=[ToolCall(id="w", name="write_shared_state",
                                                             input={"key": f"finding.{name}", "value": f"{name} found X"})],
                               stop_reason="tool_use", input_tokens=10, output_tokens=5)
        if "coordinator" in system_prompt:
            if len(messages) == 1:  # the task: fan out
                calls = [ToolCall(id=f"d{i}", name="delegate_to_agent",
                                  input={"agent_id": a, "task": f"part {i}"}) for i, a in enumerate(t.fan_out)]
                return LLMResponse(text="", tool_calls=calls, stop_reason="tool_use", input_tokens=10, output_tokens=5)
            return LLMResponse(text="Summary:\n" + str(messages[-1]["content"]), stop_reason="end_turn",
                               input_tokens=10, output_tokens=5)
        seconds = float(system_prompt.split("child:")[1].split()[0])
        start = time.perf_counter()
        await asyncio.sleep(seconds)
        t.child_calls.append((system_prompt.split()[0], start, time.perf_counter()))
        return LLMResponse(text=f"answer after {seconds}s", stop_reason="end_turn", input_tokens=10, output_tokens=5)
    monkeypatch.setattr(FakeAdapter, "call", model)
    try:
        yield t
    finally:
        async with factory() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()
        await engine.dispose()


async def _team(tree: Tree, *seconds: float, budget: float = 0.5, notes: bool = False) -> str:
    children = [await tree.agent(f"child:{s} worker{i}" + (" writes" if notes else ""), budget=budget)
                for i, s in enumerate(seconds)]
    tree.fan_out = children
    return await tree.agent("coordinator reads notes" if notes else "coordinator", allowed=children)


async def test_children_of_one_turn_run_side_by_side_and_answer_in_order(tree, monkeypatch):
    from app.config import get_settings
    coordinator = await _team(tree, 1.0, 1.5, 2.0)
    monkeypatch.setattr(get_settings(), "TOOL_CALL_CONCURRENCY", 1)
    seq_id, one_by_one = await tree.run(coordinator)
    monkeypatch.setattr(get_settings(), "TOOL_CALL_CONCURRENCY", 4)
    par_id, side_by_side = await tree.run(coordinator)
    print(f"\nfan-out of 3 children (1.0 s, 1.5 s, 2.0 s): one at a time {one_by_one:.2f} s, "
          f"side by side {side_by_side:.2f} s ({1 - side_by_side / one_by_one:.0%} less)")
    assert one_by_one >= 4.5 and side_by_side < 3.0
    root, children = await tree.runs(par_id)
    assert root.status == "success" and [c.status for c in children] == ["success"] * 3
    # Fan-in: the coordinator read the results in the order it asked for them.
    assert root.result.index("after 1.0s") < root.result.index("after 1.5s") < root.result.index("after 2.0s")
    assert {c.depth for c in children} == {1} and {c.parent_run_id for c in children} == {par_id}


async def test_a_slow_child_stops_at_its_deadline_and_the_coordinator_still_answers(tree, monkeypatch):
    """Root deadline 10 s, fan-in reserve 4 s: children must end by ~6 s. The
    slow one (30 s) ends as `timeout` there — not at its own 10 s, which would
    take the coordinator down with it — and the coordinator answers from the
    other two."""
    from app.core import collaboration
    from app.core.engine import core as engine_core
    from app.tools import delegate
    monkeypatch.setattr(engine_core, "TIMEOUT_SECONDS", 10)
    monkeypatch.setattr(collaboration, "COLLAB_TREE_BUDGET_SECONDS", 0)
    monkeypatch.setattr(collaboration, "FAN_IN_RESERVE_SECONDS", 4)
    monkeypatch.setattr(delegate, "FAN_IN_RESERVE_SECONDS", 4)
    monkeypatch.setattr(delegate, "CHILD_STOP_GRACE_SECONDS", 2)
    monkeypatch.setattr(delegate, "MIN_CHILD_SECONDS", 1)
    coordinator = await _team(tree, 0.5, 30, 0.5)
    root_id, took = await tree.run(coordinator)
    root, children = await tree.runs(root_id)
    assert [c.status for c in children] == ["success", "timeout", "success"]
    assert root.status == "success" and took < 9
    assert "ran out of time" in root.result and root.result.count("answer after 0.5s") == 2
    assert 5 <= children[1].duration_ms / 1000 <= 7.5  # the propagated deadline, not its own 10 s


async def test_children_started_together_still_stop_at_the_tree_limit(tree):
    """Five delegate calls in one turn, MAX_CHILD_RUNS = 3: admitted under the
    tree's lock, exactly three children exist — not five."""
    coordinator = await _team(tree, 0.3, 0.3, 0.3, 0.3, 0.3)
    root_id, _ = await tree.run(coordinator)
    root, children = await tree.runs(root_id)
    assert len(children) == 3 and root.status == "success"
    assert root.result.count("Collaboration limit reached") == 2


async def test_running_childrens_budgets_are_reserved_against_the_tree_cost_cap(tree):
    """Children with a $4 budget each, tree cap $10: while two run, a third
    could take the tree to $12 — refused, though nothing is spent yet."""
    coordinator = await _team(tree, 0.5, 0.5, 0.5, budget=4.0)
    root_id, _ = await tree.run(coordinator)
    root, children = await tree.runs(root_id)
    assert len(children) == 2 and root.result.count("cost budget reached") == 1


async def test_children_running_side_by_side_share_notes_the_coordinator_reads(tree):
    """Shared state: each child leaves a note while they run in parallel; at
    fan-in the coordinator reads them all — one tree, every writer named."""
    from app.models.run_shared_state import RunSharedState
    coordinator = await _team(tree, 0.3, 0.3, 0.3, notes=True)
    root_id, _ = await tree.run(coordinator)
    root, children = await tree.runs(root_id)
    assert root.status == "success" and [c.status for c in children] == ["success"] * 3
    async with tree.factory() as db:
        notes = (await db.execute(select(RunSharedState).where(RunSharedState.root_run_id == root_id)
                                  .order_by(RunSharedState.key))).scalars().all()
    assert [n.key for n in notes] == ["finding.worker0", "finding.worker1", "finding.worker2"]
    assert {n.written_by_run_id for n in notes} == {c.id for c in children}
    read = [c for s in root.steps for c in s["tool_calls"] if c["name"] == "read_shared_state"]
    assert all(f"worker{i} found X" in read[0]["result"] for i in range(3))


async def test_a_multi_step_collaborator_runs_its_steps_within_the_callers_deadline(tree, monkeypatch):
    """A multi-step agent called as a sub-agent: its steps get the caller's
    deadline too. Its slow second step stops at ~6 s (root 10 s − reserve 4 s)
    — before, the steps had only their own budgets, the delegate tool gave up
    on the whole multi-step run and left it running."""
    from app.core import collaboration
    from app.core.engine import core as engine_core
    from app.models.agent import Agent
    from app.models.run import Run
    from app.tools import delegate
    monkeypatch.setattr(engine_core, "TIMEOUT_SECONDS", 10)
    monkeypatch.setattr(collaboration, "COLLAB_TREE_BUDGET_SECONDS", 0)
    monkeypatch.setattr(collaboration, "FAN_IN_RESERVE_SECONDS", 4)
    monkeypatch.setattr(delegate, "FAN_IN_RESERVE_SECONDS", 4)
    monkeypatch.setattr(delegate, "CHILD_STOP_GRACE_SECONDS", 2)
    monkeypatch.setattr(delegate, "MIN_CHILD_SECONDS", 1)
    from app.workers import pipeline_runner
    monkeypatch.setattr(pipeline_runner, "MIN_STEP_SECONDS", 1)
    fast, slow = await tree.agent("child:0.5 stepA"), await tree.agent("child:30 stepB")
    steps = [{"step_number": 1, "step_type": "agent", "agent_id": fast, "task_template": "{{input}}"},
             {"step_number": 2, "step_type": "agent", "agent_id": slow, "task_template": "{{step_1.result}}"}]
    async with tree.factory() as db:
        multi = Agent(user_id=tree.user.id, name="Two steps", system_prompt="multi", model_preference="loadtest-fake",
                      pipeline=steps)
        db.add(multi)
        await db.commit()
    helper = await tree.agent("child:0.5 helper")
    tree.fan_out = [multi.id, helper]
    coordinator = await tree.agent("coordinator", allowed=tree.fan_out)
    root_id, took = await tree.run(coordinator)
    async with tree.factory() as db:
        runs = (await db.execute(select(Run).where(Run.root_run_id == root_id))).scalars().all()
        root = await db.get(Run, root_id)
    by_agent = {r.agent_id: r for r in runs}
    assert root.status == "success" and took < 9
    assert all(r.status not in ("running", "pending") for r in runs)  # nothing left behind
    assert by_agent[helper].status == "success" and by_agent[multi.id].status in ("error", "timeout")
    step2 = by_agent[slow]
    assert step2.status == "timeout" and 4.5 <= step2.duration_ms / 1000 <= 7.5
    assert "answer after 0.5s" in root.result


async def test_sub_agents_keep_the_coordinators_guardrails(tree):
    """docs/GUARDRAILS_PLAN.md G1: a sub-agent's own agent has no guardrails;
    its run still gets the coordinator's (runs.guard_floor)."""
    from app.models.agent import Agent
    coordinator = await _team(tree, 0.1, 0.1)
    async with tree.factory() as db:
        a = await db.get(Agent, coordinator)
        a.guardrails = {"pii": {"input": "hide"}, "injection": {"mode": "warn", "lock_actions": True}}
        await db.commit()
    root_id, _ = await tree.run(coordinator)
    root, children = await tree.runs(root_id)
    assert root.status == "success" and len(children) == 2
    for c in children:
        assert c.guard_floor["config"]["pii"]["input"] == "hide"
        assert c.guard_floor["config"]["injection"] == {"mode": "warn", "lock_actions": True, "detector": "patterns"}
        assert c.guard_floor["tainted_by"] is None  # the coordinator read nothing suspicious
