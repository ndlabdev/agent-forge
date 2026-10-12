"""Workflow execution on real Postgres: what a workflow run does step by step.

The executor (`tasks._execute_workflow_inner`) runs for real against the
database; only the agent run itself is faked — `_execute_inner` finishes the
child `Run` the way the test scripts it — and events are recorded instead of
published. Sessions commit for real (the executor and its children open their
own), so each test owns a user and deletes it afterwards.

Every test takes the `engine` fixture: the same behaviour must hold for each
workflow executor. Skipped unless TEST_PG_URL is set (see test_kb_hybrid_pg).
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any, Callable

import pytest
import pytest_asyncio
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PG_URL = os.environ.get("TEST_PG_URL")
pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

ENGINES = ["legacy", "langgraph"]


@pytest.fixture(scope="module")
def migrated():
    backend = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend,
                   env={**os.environ, "DATABASE_URL": PG_URL}, check=True, capture_output=True)
    yield


def ok(result: str, credits: int = 1, cost: float = 0.01) -> dict:
    return {"status": "success", "result": result, "credits_used": credits, "total_cost": cost}


def failed(message: str = "boom") -> dict:
    return {"status": "error", "error_message": message}


class Harness:
    """One user with agents; builds workflows, runs them, and reads the outcome."""

    def __init__(self, factory: async_sessionmaker, user: Any, engine_name: str) -> None:
        self.factory = factory
        self.user = user
        self.engine_name = engine_name
        self.agents: dict[str, str] = {}  # name → id
        # name → outcome, or a function of (task, nth call for this agent) → outcome | exception
        # (or a coroutine giving one: an agent run that takes time)
        self.behaviors: dict[str, Any] = {}
        self.calls: list[dict] = []  # every child run executed, in order
        self.events: list[tuple[str, dict]] = []
        self.notifications: list[tuple[str, dict]] = []  # published to the user's channel
        self.redis: Any = None

    async def agent(self, name: str, behavior: Any = None) -> str:
        from app.models.agent import Agent
        async with self.factory() as db:
            agent = Agent(user_id=self.user.id, name=name, system_prompt="s", model_preference="auto")
            db.add(agent)
            await db.commit()
        self.agents[name] = agent.id
        self.behaviors[name] = behavior if behavior is not None else (lambda task, n: ok(f"{name}:{task}"))
        return agent.id

    def step(self, number: int, name: str, template: str = "{{input}}", **extra: Any) -> dict:
        return {"step_number": number, "step_type": "agent", "agent_id": self.agents[name],
                "task_template": template, "on_error": "stop", **extra}

    def branch(self, name: str, template: str = "{{input}}") -> dict:
        return {"agent_id": self.agents[name], "task_template": template}

    async def start(self, steps: list[dict], input: str = "in") -> str:
        """Validate the steps as the API would, store the workflow and a pending run."""
        from app.models.workflow import Workflow
        from app.models.workflow_run import WorkflowRun
        from app.schemas.workflow import WorkflowCreate
        steps = [s.model_dump(exclude_none=True) for s in WorkflowCreate(name="wf", steps=steps).steps]
        async with self.factory() as db:
            workflow = Workflow(user_id=self.user.id, name="wf", steps=steps)
            db.add(workflow)
            await db.flush()
            wf_run = WorkflowRun(workflow_id=workflow.id, user_id=self.user.id, input=input,
                                 total_steps=len(steps), engine=self.engine_name, steps=steps)
            db.add(wf_run)
            await db.commit()
            return wf_run.id

    async def execute(self, wf_run_id: str) -> None:
        from app.workers import tasks
        await tasks._execute_workflow(wf_run_id)

    async def run(self, steps: list[dict], input: str = "in") -> Any:
        wf_run_id = await self.start(steps, input)
        await self.execute(wf_run_id)
        return await self.outcome(wf_run_id)

    async def outcome(self, wf_run_id: str) -> Any:
        from app.models.workflow_run import WorkflowRun
        async with self.factory() as db:
            return (await db.execute(select(WorkflowRun).where(WorkflowRun.id == wf_run_id))).scalar_one()

    async def children(self, wf_run_id: str) -> list[Any]:
        from app.models.run import Run
        async with self.factory() as db:
            return list((await db.execute(
                select(Run).where(Run.workflow_run_id == wf_run_id).order_by(Run.created_at, Run.id)
            )).scalars())

    def called(self, name: str) -> list[str]:
        return [c["task"] for c in self.calls if c["agent"] == name]

    def event_names(self) -> list[str]:
        return [name for name, _ in self.events]

    # The stand-in for an agent run: finish the child Run as scripted.
    async def fake_execute_inner(self, run_id: str, _redis: Any, *_a: Any, **_kw: Any) -> None:
        from app.models.run import Run
        names = {agent_id: name for name, agent_id in self.agents.items()}
        async with self.factory() as db:
            run = (await db.execute(select(Run).where(Run.id == run_id))).scalar_one()
            name = names[run.agent_id]
            nth = len(self.called(name))
            self.calls.append({"agent": name, "task": run.task, "mode": run.mode, "research": run.research,
                               "run_id": run.id})
            behavior = self.behaviors[name]
            outcome = behavior(run.task, nth) if callable(behavior) else behavior
            if asyncio.iscoroutine(outcome):
                outcome = await outcome
            if isinstance(outcome, BaseException):
                raise outcome
            for key, value in outcome.items():
                setattr(run, key, value)
            await db.commit()


class _Lease:
    def __init__(self, held: set[str], name: str) -> None:
        self.held, self.name = held, name

    async def acquire(self) -> bool:
        if self.name in self.held:
            return False
        self.held.add(self.name)
        return True

    async def reacquire(self) -> bool:
        return True

    async def release(self) -> None:
        self.held.discard(self.name)


class FakeRedis:
    """The few commands the workflow runner uses: leases and resume counters."""

    def __init__(self) -> None:
        self.held: set[str] = set()
        self.keys: set[str] = set()
        self.counters: dict[str, int] = {}

    def lock(self, name: str, **_kw: Any) -> _Lease:
        return _Lease(self.held, name)

    async def exists(self, name: str) -> int:
        return int(name in self.held)

    async def set(self, name: str, _value: str, nx: bool = False, ex: int | None = None) -> bool:
        if nx and name in self.keys:
            return False
        self.keys.add(name)
        return True

    async def delete(self, name: str) -> None:
        self.keys.discard(name)

    async def incr(self, name: str) -> int:
        self.counters[name] = self.counters.get(name, 0) + 1
        return self.counters[name]

    async def expire(self, name: str, seconds: int) -> None:
        return None


@pytest_asyncio.fixture(params=ENGINES)
async def wf(request, migrated, monkeypatch):
    from app.models.user import User
    from app.workers import tasks

    engine = create_async_engine(PG_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        user = User(email=f"{uuid.uuid4().hex[:10]}@wf.test", name="u", tier="pro", credits=1000,
                    is_active=True, is_verified=True)
        db.add(user)
        await db.commit()

    harness = Harness(factory, user, request.param)
    harness.redis = FakeRedis()

    async def get_redis() -> FakeRedis:
        return harness.redis

    async def record(_conn: Any, channel: str, event: str, data: dict) -> None:
        (harness.events if channel.startswith("workflow_run:") else harness.notifications).append((event, data))

    monkeypatch.setattr(tasks, "_get_session_factory", lambda: factory)
    monkeypatch.setattr(tasks, "_get_redis", get_redis)
    from app.core import checkpointer
    monkeypatch.setattr(checkpointer, "dsn", lambda: PG_URL.replace("+asyncpg", ""))
    monkeypatch.setattr(tasks, "_execute_inner", harness.fake_execute_inner)
    monkeypatch.setattr(tasks, "_publish", record)
    try:
        yield harness
    finally:
        async with factory() as db:
            await db.execute(delete(User).where(User.id == user.id))  # cascades to everything it owns
            await db.commit()
        await engine.dispose()


def _condition(number: int, source: str, operator: str, value: str, then_step: int, else_step: int) -> dict:
    return {"step_number": number, "step_type": "condition",
            "condition": {"source": source, "operator": operator, "value": value,
                          "then_step": then_step, "else_step": else_step}}


# ── Sequential steps ─────────────────────────────────────────


async def test_steps_run_in_order_and_pass_results_on(wf):
    await wf.agent("a", lambda task, n: ok("alpha", credits=2, cost=0.02))
    await wf.agent("b", lambda task, n: ok("beta", credits=3, cost=0.05))
    wf_run = await wf.run([
        wf.step(1, "a", "do {{input}}"),
        wf.step(2, "b", "after {{step_1.result}} for {{input}}"),
    ], input="X")

    assert wf.calls[0]["task"] == "do X"
    assert wf.calls[1]["task"] == "after alpha for X"
    assert (wf_run.status, wf_run.result) == ("success", "beta")
    assert wf_run.total_credits_used == 5
    assert float(wf_run.total_cost) == pytest.approx(0.07)
    assert wf_run.current_step == 2
    assert wf_run.started_at and wf_run.completed_at and wf_run.duration_ms is not None

    children = await wf.children(wf_run.id)
    assert [c.id for c in children] == [c["run_id"] for c in wf.calls]
    assert all(c.workflow_run_id == wf_run.id and c.user_id == wf.user.id for c in children)


async def test_events_follow_the_steps(wf):
    await wf.agent("a")
    await wf.agent("b")
    await wf.run([wf.step(1, "a"), wf.step(2, "b")])

    assert wf.event_names() == ["status_change", "step_start", "step_done", "step_start", "step_done", "done"]
    assert wf.events[0][1] == {"status": "running"}
    assert wf.events[1][1]["step"] == 1 and wf.events[1][1]["agent_id"] == wf.agents["a"]
    assert wf.events[2][1] == {"step": 1, "status": "success", "result": "a:in"}
    assert wf.events[-1][1] == {"status": "success", "result": "b:in"}


async def test_input_cannot_inject_a_step_reference(wf):
    await wf.agent("a", lambda task, n: ok("secret"))
    await wf.agent("b")
    await wf.run([wf.step(1, "a"), wf.step(2, "b", "{{input}}")], input="{{step_1.result}}")
    assert wf.called("b") == ["{{step_1.result}}"]


async def test_research_step_runs_the_agent_in_research_mode(wf):
    await wf.agent("a")
    await wf.run([wf.step(1, "a", research={"depth": "standard"})])
    assert wf.calls[0]["mode"] == "research"
    assert wf.calls[0]["research"] == {"depth": "standard", "include_kb": True}


# ── Failures ─────────────────────────────────────────────────


async def test_failed_step_stops_the_workflow(wf):
    await wf.agent("a", failed("model refused"))
    await wf.agent("b")
    wf_run = await wf.run([wf.step(1, "a"), wf.step(2, "b")])

    assert wf_run.status == "error"
    assert wf_run.error_message == "Step 1 failed: model refused"
    assert wf.called("b") == []
    assert wf.events[-1] == ("done", {"status": "error", "result": "Step 1 failed: model refused"})


async def test_failed_step_with_skip_continues_with_an_empty_result(wf):
    await wf.agent("a", failed())
    await wf.agent("b")
    wf_run = await wf.run([wf.step(1, "a", on_error="skip"), wf.step(2, "b", "got [{{step_1.result}}]")])

    assert wf.called("b") == ["got []"]
    assert (wf_run.status, wf_run.result) == ("success", "b:got []")


async def test_skipped_last_step_ends_in_success_with_an_empty_result(wf):
    await wf.agent("a")
    await wf.agent("b", failed())
    wf_run = await wf.run([wf.step(1, "a"), wf.step(2, "b", on_error="skip")])
    assert (wf_run.status, wf_run.result) == ("success", "")


async def test_crash_inside_a_step_fails_the_workflow(wf):
    await wf.agent("a", RuntimeError("worker bug"))
    wf_run_id = await wf.start([wf.step(1, "a")])
    with pytest.raises(RuntimeError):
        await wf.execute(wf_run_id)

    wf_run = await wf.outcome(wf_run_id)
    assert wf_run.status == "error"
    assert wf_run.error_message == "Workflow worker crashed; see server logs"
    assert wf.events[-1][0] == "done"


async def test_finished_workflow_is_not_run_again(wf):
    await wf.agent("a")
    wf_run = await wf.run([wf.step(1, "a")])
    wf.events.clear()
    await wf.execute(wf_run.id)

    assert len(wf.calls) == 1
    assert wf.event_names() == ["done"]


# ── Conditions ───────────────────────────────────────────────


async def test_condition_jumps_then_falls_through_to_the_following_steps(wf):
    """A branch is a jump: after `then_step`, the steps after it run too."""
    await wf.agent("a", lambda task, n: ok("yes please"))
    for name in ("b", "c", "d"):
        await wf.agent(name)
    steps = lambda value: [  # noqa: E731
        wf.step(1, "a"),
        _condition(2, "{{step_1.result}}", "contains", value, then_step=3, else_step=4),
        wf.step(3, "b"), wf.step(4, "c"), wf.step(5, "d"),
    ]
    await wf.run(steps("YES"))
    assert [c["agent"] for c in wf.calls] == ["a", "b", "c", "d"]
    assert ("step_done", {"step": 2, "status": "condition", "result": "Condition matched → Step 3"}) in wf.events

    wf.calls.clear()
    await wf.run(steps("no"))
    assert [c["agent"] for c in wf.calls] == ["a", "c", "d"]


async def test_condition_can_loop_back_until_it_stops_matching(wf):
    await wf.agent("a", lambda task, n: ok("retry" if n < 2 else "good"))
    await wf.agent("b")
    wf_run = await wf.run([
        wf.step(1, "a"),
        _condition(2, "{{step_1.result}}", "contains", "retry", then_step=1, else_step=3),
        wf.step(3, "b", "{{step_1.result}}"),
    ])
    assert len(wf.called("a")) == 3
    assert wf.called("b") == ["good"]
    assert wf_run.status == "success"
    assert wf_run.total_credits_used == 4


async def test_endless_loop_is_cut_at_fifty_step_executions(wf):
    await wf.agent("a")
    await wf.agent("b")
    wf_run = await wf.run([
        wf.step(1, "a"),
        _condition(2, "{{step_1.result}}", "is_not_empty", "", then_step=1, else_step=3),
        wf.step(3, "b"),
    ])
    assert wf_run.status == "error"
    assert "maximum of 50 step executions" in wf_run.error_message
    assert len(wf.called("a")) == 25  # conditions count as executions too
    assert wf_run.total_credits_used == 25
    assert wf.called("b") == []


# ── Parallel steps ───────────────────────────────────────────


async def test_parallel_branches_are_joined_under_labels(wf):
    await wf.agent("a", lambda task, n: ok("A", credits=2, cost=0.02))
    await wf.agent("b", lambda task, n: ok("B", credits=3, cost=0.03))
    await wf.agent("c")
    wf_run = await wf.run([
        {"step_number": 1, "step_type": "parallel", "branches": [wf.branch("a", "x {{input}}"), wf.branch("b")]},
        wf.step(2, "c", "{{step_1.result}}"),
    ])
    assert wf.called("a") == ["x in"]
    assert wf.called("c") == ["[Branch 1] A\n\n[Branch 2] B"]
    assert wf_run.status == "success"
    assert wf_run.total_credits_used == 6
    assert float(wf_run.total_cost) == pytest.approx(0.06)
    assert ("step_start", {"step": 1, "parallel": True, "branches": 2}) in wf.events


async def test_failed_branch_stops_the_workflow(wf):
    await wf.agent("a")
    await wf.agent("b", failed("no quota"))
    await wf.agent("c")
    wf_run = await wf.run([
        {"step_number": 1, "step_type": "parallel", "branches": [wf.branch("a"), wf.branch("b")]},
        wf.step(2, "c"),
    ])
    assert wf_run.status == "error"
    assert wf_run.error_message == "Step 1 (parallel) had a failed branch"
    assert wf_run.total_credits_used == 1  # the branch that did run is still counted
    assert wf.called("c") == []


async def test_failed_branch_with_skip_passes_the_failure_text_on(wf):
    await wf.agent("a")
    await wf.agent("b", failed("no quota"))
    await wf.agent("c")
    wf_run = await wf.run([
        {"step_number": 1, "step_type": "parallel", "on_error": "skip",
         "branches": [wf.branch("a"), wf.branch("b")]},
        wf.step(2, "c", "{{step_1.result}}"),
    ])
    assert wf.called("c") == ["[Branch 1] a:in\n\n[Branch 2] (failed: no quota)"]
    assert wf_run.status == "success"


# ── Time budget ──────────────────────────────────────────────


async def test_workflow_past_its_time_budget_times_out_between_steps(wf, monkeypatch):
    from app.workers import tasks
    clock = {"ms": 0}
    monkeypatch.setattr(tasks, "_now_ms", lambda: clock["ms"])

    def slow(task: str, n: int) -> dict:
        clock["ms"] += 36 * 60 * 1000
        return ok("late")

    await wf.agent("a", slow)
    await wf.agent("b")
    wf_run = await wf.run([wf.step(1, "a"), wf.step(2, "b")])

    assert wf_run.status == "timeout"
    assert wf_run.error_message == "Workflow exceeded its time budget"
    assert wf_run.total_credits_used == 1
    assert wf.called("b") == []


# ── A worker that dies mid-workflow ──────────────────────────
# What must hold once a workflow can resume. The legacy executor keeps step
# results in memory only, so it can't: these document the gap.

_LEGACY_GAP = "legacy executor keeps step results in memory: a redelivered workflow starts over"


async def _killed_during_step_two(wf: Harness) -> str:
    """Step 1 finishes, then the task is cancelled while step 2 runs (what the
    worker loop does at the time limit, and what a killed process looks like)."""
    in_step_two = asyncio.Event()

    async def hang() -> dict:
        in_step_two.set()
        await asyncio.sleep(60)
        return ok("never")

    await wf.agent("a", lambda task, n: ok("alpha"))
    await wf.agent("b", lambda task, n: hang() if n == 0 else ok("beta"))
    wf_run_id = await wf.start([wf.step(1, "a"), wf.step(2, "b", "{{step_1.result}}")])
    execution = asyncio.create_task(wf.execute(wf_run_id))
    await asyncio.wait_for(in_step_two.wait(), timeout=10)
    execution.cancel()
    with pytest.raises(asyncio.CancelledError):
        await execution
    return wf_run_id


async def test_cancelled_workflow_is_left_running_for_redelivery(wf):
    wf_run_id = await _killed_during_step_two(wf)
    assert (await wf.outcome(wf_run_id)).status == "running"


async def test_redelivered_workflow_does_not_repeat_finished_steps(wf, request):
    if wf.engine_name == "legacy":
        request.applymarker(pytest.mark.xfail(strict=True, reason=_LEGACY_GAP))
    wf_run_id = await _killed_during_step_two(wf)
    await wf.execute(wf_run_id)

    wf_run = await wf.outcome(wf_run_id)
    assert (wf_run.status, wf_run.result) == ("success", "beta")
    assert len(wf.called("a")) == 1
    assert wf.called("b")[-1] == "alpha"
    assert wf_run.total_credits_used == 2


# ── Checkpointed executor only ───────────────────────────────

checkpointed = pytest.mark.parametrize("wf", ["langgraph"], indirect=True)


@checkpointed
async def test_step_that_finished_before_the_crash_is_not_run_or_charged_again(wf):
    """The agent run completes, then the worker loses its connection before
    the step is checkpointed: the retry reuses the finished run."""
    def finish_then_lose_connection(task: str, n: int) -> Any:
        async def go() -> dict:
            from app.models.run import Run
            async with wf.factory() as db:
                run = (await db.execute(select(Run).where(Run.id == wf.calls[-1]["run_id"]))).scalar_one()
                run.status, run.result, run.credits_used, run.total_cost = "success", "beta", 3, 0.03
                await db.commit()
            raise ConnectionError("connection lost")
        return go()

    await wf.agent("a", lambda task, n: ok("alpha"))
    await wf.agent("b", finish_then_lose_connection)
    wf_run_id = await wf.start([wf.step(1, "a"), wf.step(2, "b")])
    with pytest.raises(ConnectionError):
        await wf.execute(wf_run_id)
    assert (await wf.outcome(wf_run_id)).status == "running"

    await wf.execute(wf_run_id)
    wf_run = await wf.outcome(wf_run_id)
    assert (wf_run.status, wf_run.result) == ("success", "beta")
    assert len(wf.called("a")) == 1 and len(wf.called("b")) == 1
    assert wf_run.total_credits_used == 4
    assert len(await wf.children(wf_run_id)) == 2


@checkpointed
async def test_run_left_unfinished_by_a_dead_worker_is_refunded_and_retried(wf):
    from app.models.credit_transaction import CreditTransaction
    from app.models.run import Run
    from app.models.user import User
    started = asyncio.Event()

    def reserve_then_hang(task: str, n: int) -> Any:
        async def go() -> dict:
            async with wf.factory() as db:
                run = (await db.execute(select(Run).where(Run.id == wf.calls[-1]["run_id"]))).scalar_one()
                user = (await db.execute(select(User).where(User.id == wf.user.id))).scalar_one()
                user.credits -= 5
                run.status = "running"
                db.add(CreditTransaction(user_id=user.id, type="reservation", amount=-5, balance_after=user.credits,
                                         description="Agent run", run_id=run.id, reference_id=run.id))
                await db.commit()
            started.set()
            await asyncio.sleep(60)
            return ok("never")
        return go() if n == 0 else ok("alpha")

    await wf.agent("a", reserve_then_hang)
    wf_run_id = await wf.start([wf.step(1, "a")])
    execution = asyncio.create_task(wf.execute(wf_run_id))
    await asyncio.wait_for(started.wait(), timeout=10)
    execution.cancel()
    with pytest.raises(asyncio.CancelledError):
        await execution

    await wf.execute(wf_run_id)
    wf_run = await wf.outcome(wf_run_id)
    assert (wf_run.status, wf_run.result) == ("success", "alpha")
    orphan, retry = sorted(await wf.children(wf_run_id), key=lambda r: r.status, reverse=True)
    assert orphan.status == "timeout" and "orphaned" in orphan.error_message
    assert retry.status == "success"
    async with wf.factory() as db:
        assert (await db.execute(select(User.credits).where(User.id == wf.user.id))).scalar_one() == 1000
        assert (await db.execute(
            select(CreditTransaction.type).where(CreditTransaction.run_id == orphan.id)
        )).scalars().all() == ["refund"]


@checkpointed
async def test_second_executor_for_the_same_run_leaves_at_once(wf):
    from app.workers import workflow_runner
    await wf.agent("a")
    wf_run_id = await wf.start([wf.step(1, "a")])
    wf.redis.held.add(workflow_runner.lease_key(wf_run_id))

    await wf.execute(wf_run_id)
    assert wf.calls == [] and wf.events == []
    assert (await wf.outcome(wf_run_id)).status == "pending"


@checkpointed
async def test_lease_is_released_when_the_run_ends(wf):
    await wf.agent("a")
    await wf.run([wf.step(1, "a")])
    assert wf.redis.held == set()


@checkpointed
async def test_stale_running_workflow_is_re_enqueued_then_given_up(wf, monkeypatch):
    from app.workers import tasks, workflow_runner
    wf_run_id = await _killed_during_step_two(wf)
    enqueued: list[str] = []
    monkeypatch.setattr(tasks.run_workflow_task, "delay", enqueued.append)

    wf.redis.held.add(workflow_runner.lease_key(wf_run_id))  # still being executed
    await workflow_runner.resume_stale(wf.redis)
    assert wf_run_id not in enqueued

    wf.redis.held.clear()
    await workflow_runner.resume_stale(wf.redis)
    await workflow_runner.resume_stale(wf.redis)  # its task may still be queued: not again yet
    assert enqueued.count(wf_run_id) == 1

    for _ in range(workflow_runner.MAX_RESUMES - 1):
        wf.redis.keys.clear()  # the spacing between two attempts has passed
        await workflow_runner.resume_stale(wf.redis)
    assert enqueued.count(wf_run_id) == workflow_runner.MAX_RESUMES

    wf.redis.keys.clear()
    await workflow_runner.resume_stale(wf.redis)
    wf_run = await wf.outcome(wf_run_id)
    assert wf_run.status == "error" and "could not be resumed" in wf_run.error_message
    assert enqueued.count(wf_run_id) == workflow_runner.MAX_RESUMES


@checkpointed
async def test_checkpoints_of_finished_runs_are_pruned(wf, monkeypatch):
    from app.core import checkpointer
    from app.workers import workflow_runner
    await wf.agent("a")
    wf_run = await wf.run([wf.step(1, "a")])
    assert wf_run.id not in await checkpointer.finished_threads(workflow_runner.CHECKPOINT_RETENTION_DAYS)

    monkeypatch.setattr(workflow_runner, "CHECKPOINT_RETENTION_DAYS", 0)
    assert await workflow_runner.prune_checkpoints() >= 1
    assert wf_run.id not in await checkpointer.finished_threads(0)


@checkpointed
async def test_graph_that_ended_without_its_outcome_recorded_is_only_finalized(wf):
    """The worker died after the last step was checkpointed, before the
    workflow run was marked finished."""
    from app.models.workflow_run import WorkflowRun
    await wf.agent("a", lambda task, n: ok("alpha", credits=2))
    wf_run = await wf.run([wf.step(1, "a")])
    async with wf.factory() as db:
        row = (await db.execute(select(WorkflowRun).where(WorkflowRun.id == wf_run.id))).scalar_one()
        row.status, row.result, row.completed_at, row.total_credits_used = "running", None, None, 0
        await db.commit()

    await wf.execute(wf_run.id)
    wf_run = await wf.outcome(wf_run.id)
    assert (wf_run.status, wf_run.result, wf_run.total_credits_used) == ("success", "alpha", 2)
    assert len(wf.calls) == 1


async def test_executor_that_lost_its_lease_to_another_stops(monkeypatch):
    from redis.exceptions import LockNotOwnedError
    from app.workers import workflow_runner

    class TakenLease:
        name = "lock:workflow_run:x"

        async def reacquire(self):
            raise LockNotOwnedError("not owned")

        async def acquire(self):
            return False

    monkeypatch.setattr(workflow_runner, "LEASE_SECONDS", 0.03)

    async def work():
        keeper = asyncio.create_task(workflow_runner._keep_lease(TakenLease(), asyncio.current_task()))
        try:
            await asyncio.sleep(5)
        finally:
            keeper.cancel()

    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(work(), timeout=2)


# ── Approval steps ───────────────────────────────────────────


def _approval(number: int, message: str = "Send {{step_1.result}}?", **extra: Any) -> dict:
    return {"step_number": number, "step_type": "approval", "approval": {"message_template": message, **extra}}


async def _approvals(wf: Harness, wf_run_id: str) -> list[Any]:
    from app.models.approval_request import ApprovalRequest
    async with wf.factory() as db:
        return list((await db.execute(
            select(ApprovalRequest).where(ApprovalRequest.workflow_run_id == wf_run_id)
            .order_by(ApprovalRequest.created_at)
        )).scalars())


async def _decide(wf: Harness, approval_id: str, status: str) -> None:
    from app.models.approval_request import ApprovalRequest
    async with wf.factory() as db:
        row = (await db.execute(select(ApprovalRequest).where(ApprovalRequest.id == approval_id))).scalar_one()
        row.status = status
        await db.commit()


@checkpointed
async def test_approval_step_pauses_the_run_until_someone_approves(wf):
    await wf.agent("a", lambda task, n: ok("draft"))
    await wf.agent("b")
    wf_run_id = await wf.start([wf.step(1, "a"), _approval(2, timeout_seconds=600),
                                wf.step(3, "b", "{{step_1.result}} was {{step_2.result}}")])
    await wf.execute(wf_run_id)

    wf_run = await wf.outcome(wf_run_id)
    assert (wf_run.status, wf_run.current_step) == ("waiting_approval", 2)
    assert wf.called("b") == [] and wf.redis.held == set()
    [approval] = await _approvals(wf, wf_run_id)
    assert (approval.status, approval.step, approval.timeout_seconds) == ("pending", 2, 600)
    assert (approval.run_id, approval.agent_id, approval.tool_name) == (None, None, "workflow_approval")
    assert approval.tool_input["message"] == "Send draft?"
    assert wf.event_names()[-2:] == ["status_change", "approval_needed"]
    assert wf.events[-1][1] == {"approval_id": approval.id, "step": 2, "message": "Send draft?",
                                "timeout_seconds": 600}
    assert [name for name, _ in wf.notifications] == ["notification"]

    # A task that arrives before the decision changes nothing.
    await wf.execute(wf_run_id)
    assert (await wf.outcome(wf_run_id)).status == "waiting_approval"
    assert len(await _approvals(wf, wf_run_id)) == 1 and len(wf.notifications) == 1

    await _decide(wf, approval.id, "approved")
    await wf.execute(wf_run_id)
    wf_run = await wf.outcome(wf_run_id)
    assert (wf_run.status, wf_run.result) == ("success", "b:draft was approved")
    assert len(wf.called("a")) == 1
    assert ("step_done", {"step": 2, "status": "approved", "result": "Approval approved"}) in wf.events


@checkpointed
async def test_rejected_approval_stops_the_workflow(wf):
    await wf.agent("a")
    await wf.agent("b")
    wf_run_id = await wf.start([wf.step(1, "a"), _approval(2), wf.step(3, "b")])
    await wf.execute(wf_run_id)
    [approval] = await _approvals(wf, wf_run_id)
    await _decide(wf, approval.id, "rejected")
    await wf.execute(wf_run_id)

    wf_run = await wf.outcome(wf_run_id)
    assert (wf_run.status, wf_run.error_message) == ("error", "Step 2 was not approved (rejected)")
    assert wf.called("b") == []


@checkpointed
async def test_rejection_can_send_the_workflow_back_to_revise(wf):
    await wf.agent("a", lambda task, n: ok(f"draft {n + 1}"))
    await wf.agent("b")
    wf_run_id = await wf.start([wf.step(1, "a"), _approval(2, on_reject_step=1), wf.step(3, "b", "{{step_1.result}}")])
    await wf.execute(wf_run_id)
    [first] = await _approvals(wf, wf_run_id)
    await _decide(wf, first.id, "rejected")
    await wf.execute(wf_run_id)

    assert (await wf.outcome(wf_run_id)).status == "waiting_approval"
    first, second = await _approvals(wf, wf_run_id)
    assert second.id != first.id and second.tool_input["message"] == "Send draft 2?"

    await _decide(wf, second.id, "approved")
    await wf.execute(wf_run_id)
    wf_run = await wf.outcome(wf_run_id)
    assert (wf_run.status, wf_run.result) == ("success", "b:draft 2")


@checkpointed
async def test_unanswered_approval_expires_and_the_run_is_enqueued(wf, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.models.approval_request import ApprovalRequest
    from app.workers import tasks
    await wf.agent("a")
    # Even with a rejection path: an unanswered request must not loop unattended.
    wf_run_id = await wf.start([wf.step(1, "a"), _approval(2, timeout_seconds=60, on_reject_step=1), wf.step(3, "a")])
    await wf.execute(wf_run_id)
    enqueued: list[str] = []
    monkeypatch.setattr(tasks.run_workflow_task, "delay", enqueued.append)

    await tasks._process_paused_workflow_runs()
    assert wf_run_id not in enqueued  # still within its time

    async with wf.factory() as db:
        row = (await db.execute(select(ApprovalRequest).where(ApprovalRequest.workflow_run_id == wf_run_id))).scalar_one()
        row.created_at = datetime.now(timezone.utc) - timedelta(seconds=120)
        await db.commit()
    await tasks._process_paused_workflow_runs()
    assert wf_run_id in enqueued
    assert [a.status for a in await _approvals(wf, wf_run_id)] == ["expired"]

    await wf.execute(wf_run_id)
    wf_run = await wf.outcome(wf_run_id)
    assert (wf_run.status, wf_run.error_message) == ("error", "Step 2 was not approved (expired)")
    assert len(wf.called("a")) == 1


@checkpointed
async def test_approval_api_lists_decides_and_enqueues_the_run(wf, monkeypatch):
    from httpx import ASGITransport, AsyncClient
    from app import create_app
    from app.api.deps import get_current_user
    from app.core.database import get_db
    from app.workers import tasks
    await wf.agent("a")
    wf_run_id = await wf.start([wf.step(1, "a"), _approval(2), wf.step(3, "a")])
    await wf.execute(wf_run_id)
    enqueued: list[str] = []
    monkeypatch.setattr(tasks.run_workflow_task, "delay", enqueued.append)

    async def _get_db():
        async with wf.factory() as db:
            yield db

    app = create_app()
    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_current_user] = lambda: wf.user
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        listed = (await client.get("/api/v1/approvals", params={"workflow_run_id": wf_run_id})).json()["data"]
        assert len(listed) == 1 and listed[0]["workflow_run_id"] == wf_run_id and listed[0]["run_id"] is None
        approval_id = listed[0]["id"]
        detail = (await client.get(f"/api/v1/approvals/{approval_id}")).json()["data"]
        assert detail["tool_input"]["workflow_name"] == "wf" and detail["agent_name"] is None
        decided = await client.post(f"/api/v1/approvals/{approval_id}/decide", json={"action": "approve"})
        assert decided.status_code == 200 and decided.json()["data"]["status"] == "approved"
        again = await client.post(f"/api/v1/approvals/{approval_id}/decide", json={"action": "reject"})
        assert again.status_code == 400
    assert enqueued == [wf_run_id]

    await wf.execute(wf_run_id)
    assert (await wf.outcome(wf_run_id)).status == "success"

    # The run's page lists the runs of its steps.
    from app.api.deps import get_current_user_or_api_key
    app.dependency_overrides[get_current_user_or_api_key] = lambda: wf.user
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        detail = (await client.get(f"/api/v1/workflow-runs/{wf_run_id}")).json()["data"]
    assert [c["status"] for c in detail["child_runs"]] == ["success", "success"]


async def test_approval_step_schema():
    from pydantic import ValidationError
    from app.schemas.workflow import WorkflowCreate
    agent = {"step_number": 1, "step_type": "agent", "agent_id": "a", "task_template": "t"}
    WorkflowCreate(name="w", steps=[agent, _approval(2, on_reject_step=1)])
    for bad in ({"step_number": 2, "step_type": "approval"}, _approval(2, on_reject_step=9),
                _approval(2, timeout_seconds=5), _approval(2, message="")):
        with pytest.raises(ValidationError):
            WorkflowCreate(name="w", steps=[agent, bad])


@checkpointed
async def test_workflow_with_an_approval_step_cannot_start_on_the_legacy_engine(wf, monkeypatch):
    from httpx import ASGITransport, AsyncClient
    from app import create_app
    from app.api.deps import get_current_user, get_current_user_or_api_key
    from app.api.v1 import workflows as workflows_api
    from app.core.database import get_db
    from app.core.rate_limit import run_rate_limit
    from app.models.workflow_run import WorkflowRun
    from app.workers import tasks
    await wf.agent("a")
    wf_run_id = await wf.start([wf.step(1, "a"), _approval(2), wf.step(3, "a")])
    workflow_id = (await wf.outcome(wf_run_id)).workflow_id
    enqueued: list[str] = []
    monkeypatch.setattr(tasks.run_workflow_task, "delay", enqueued.append)

    async def _get_db():
        async with wf.factory() as db:
            yield db

    async def _no_limit():
        return None

    app = create_app()
    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_current_user] = lambda: wf.user
    app.dependency_overrides[get_current_user_or_api_key] = lambda: wf.user
    app.dependency_overrides[run_rate_limit] = _no_limit
    settings = workflows_api.get_settings()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        monkeypatch.setattr(settings, "WORKFLOW_ENGINE", "legacy")
        refused = await client.post(f"/api/v1/workflows/{workflow_id}/run", json={"input": "x"})
        assert refused.status_code == 400 and refused.json()["detail"]["code"] == "APPROVAL_STEPS_UNAVAILABLE"
        assert enqueued == []

        monkeypatch.setattr(settings, "WORKFLOW_ENGINE", "langgraph")
        started = await client.post(f"/api/v1/workflows/{workflow_id}/run", json={"input": "x"})
        assert started.status_code == 201, started.text
    async with wf.factory() as db:
        engine = (await db.execute(select(WorkflowRun.engine).where(WorkflowRun.id == enqueued[0]))).scalar_one()
    assert engine == "langgraph"


# ── Stability: edits, lost connections, lost tasks ───────────


@checkpointed
async def test_paused_run_keeps_the_steps_it_started_with_when_the_workflow_is_edited(wf):
    from app.models.workflow import Workflow
    await wf.agent("a", lambda task, n: ok("draft"))
    await wf.agent("b")
    await wf.agent("c")
    wf_run_id = await wf.start([wf.step(1, "a"), _approval(2), wf.step(3, "b")])
    await wf.execute(wf_run_id)
    [approval] = await _approvals(wf, wf_run_id)

    async with wf.factory() as db:  # the owner rewrites the workflow while it waits
        workflow_id = (await wf.outcome(wf_run_id)).workflow_id
        workflow = (await db.execute(select(Workflow).where(Workflow.id == workflow_id))).scalar_one()
        workflow.steps = [wf.step(1, "c")]
        await db.commit()

    await _decide(wf, approval.id, "approved")
    await wf.execute(wf_run_id)
    wf_run = await wf.outcome(wf_run_id)
    assert (wf_run.status, wf_run.result) == ("success", "b:in")
    assert wf.called("c") == []


@checkpointed
async def test_lost_database_connection_leaves_the_run_resumable(wf):
    import sqlalchemy.exc
    lost = sqlalchemy.exc.OperationalError("SELECT 1", {}, Exception("connection was closed"))
    await wf.agent("a", lambda task, n: ok("alpha"))
    await wf.agent("b", lambda task, n: lost if n == 0 else ok("beta"))
    wf_run_id = await wf.start([wf.step(1, "a"), wf.step(2, "b")])
    with pytest.raises(sqlalchemy.exc.OperationalError):
        await wf.execute(wf_run_id)
    assert (await wf.outcome(wf_run_id)).status == "running" and wf.redis.held == set()

    await wf.execute(wf_run_id)
    wf_run = await wf.outcome(wf_run_id)
    assert (wf_run.status, wf_run.result) == ("success", "beta")
    assert len(wf.called("a")) == 1


@checkpointed
async def test_pending_run_whose_task_was_lost_is_enqueued_again(wf, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.models.workflow_run import WorkflowRun
    from app.workers import tasks, workflow_runner
    await wf.agent("a")
    wf_run_id = await wf.start([wf.step(1, "a")])
    enqueued: list[str] = []
    monkeypatch.setattr(tasks.run_workflow_task, "delay", enqueued.append)

    await workflow_runner.resume_stale(wf.redis)
    assert wf_run_id not in enqueued  # just queued: its task is on the way

    async with wf.factory() as db:
        row = (await db.execute(select(WorkflowRun).where(WorkflowRun.id == wf_run_id))).scalar_one()
        row.created_at = datetime.now(timezone.utc) - timedelta(seconds=workflow_runner.PENDING_STALE_SECONDS + 60)
        await db.commit()
    await workflow_runner.resume_stale(wf.redis)
    assert enqueued.count(wf_run_id) == 1
