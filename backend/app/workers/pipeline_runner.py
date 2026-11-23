"""Run a multi-step agent: the run *is* the pipeline.

An agent with `pipeline` set has steps instead of a model loop. A run of it
(`Run.mode == "pipeline"`) goes through those steps as a checkpointed graph
(core/pipeline_graph.py), saved in Postgres under the run's id. Each agent step
makes a child run — an ordinary run of a single-step agent, `parent_run_id`
this run — which pays for itself; this run costs nothing of its own and keeps
the total in `Run.pipeline`.

`execute` is entered from `tasks.agent_run._execute_inner` for every way a run can start
or continue (a new run, a redelivered task, a resume after an approval, the
stale-run sweep) and works out where the run is:

- One executor per run: a lease in Redis, held while it runs. A second task
  for the same run leaves at once.
- A step's child run has an id derived from (run, step, execution, branch,
  attempt), so a step that runs again finds the run it already made: finished
  → reused; never started → runs; left RUNNING by a dead worker → refunded and
  replaced by the next attempt.
- An approval step pauses the run like a tool approval does: the run becomes
  WAITING_APPROVAL with an ApprovalRequest of its own, and the existing
  decide → resume_agent_run path brings it back here.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import psycopg
import psycopg_pool
import redis.asyncio as aioredis
import redis.exceptions
import sqlalchemy.exc
from langgraph.types import Command
from redis.exceptions import LockError
from sqlalchemy import func, or_, select, update

from app.core import checkpointer, pipeline_graph, run_cancel
from app.core.pipeline_graph import ChildResult, ChildSpec
from app.models.agent import Agent
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.notification import Notification
from app.models.run import Run, RunStatus
from app.models.user import User
from app.workers import tasks

logger = logging.getLogger(__name__)

MODE = "pipeline"
APPROVAL_TOOL = "pipeline_approval"
LEASE_SECONDS = 90
# Attempts at one child run of a step when the worker keeps dying inside it.
MAX_CHILD_ATTEMPTS = 3
# A step isn't started with less time than this before its caller's deadline.
MIN_STEP_SECONDS = 10
# A run left without an executor is re-enqueued at most this often (its task
# may simply be waiting in the queue), and this many times before it is failed.
RESUME_SPACING_SECONDS = 600
MAX_RESUMES = 5
# A PENDING run this old with no executor lost its task: the sweep enqueues it again.
PENDING_STALE_SECONDS = 300
# How long the saved step state of a finished run is kept (to look at what happened).
CHECKPOINT_RETENTION_DAYS = 7
# A lost database / Redis connection, not a fault of the pipeline: the run
# stays RUNNING and continues from its last checkpoint — on the task's retry
# or when the sweep enqueues it again.
RETRYABLE = (
    ConnectionError, OSError,
    sqlalchemy.exc.OperationalError, sqlalchemy.exc.InterfaceError,
    psycopg.OperationalError, psycopg_pool.PoolTimeout,
    redis.exceptions.ConnectionError, redis.exceptions.TimeoutError,
)
# How long a task waits for the lease before leaving: the task that just
# paused the run may still hold it while the decision's task arrives.
LEASE_WAIT_SECONDS = 5.0
# What a step event may carry on the run's channel. That channel also feeds
# public streams (an embedded widget), so never the step's task or its result.
PROGRESS_FIELDS = ("step", "status", "parallel", "branches")
CRASHED = "The run stopped unexpectedly; see server logs"
INVALID_STEPS = "A step names an agent that isn't available to this agent"
NEEDS_APPROVER = (
    "This agent has a step that waits for a person's approval, so it can't run "
    "where nobody can be asked (for example when another agent calls it)"
)

_NAMESPACE = uuid.UUID("0c7a52f3-5a54-4e0e-8a53-6d1f1e2b7c90")


def lease_key(run_id: str) -> str:
    return f"lock:pipeline_run:{run_id}"


def _resume_queued_key(run_id: str) -> str:
    return f"pipeline_run:{run_id}:resume_queued"


def approval_id(run_id: str, request: dict) -> str:
    """The approval request of one execution of an approval step."""
    return str(uuid.uuid5(_NAMESPACE, f"{run_id}:approval:{request['step']}:{request['execution']}"))


def child_run_id(run_id: str, spec: ChildSpec, attempt: int) -> str:
    return str(uuid.uuid5(_NAMESPACE, f"{run_id}:{spec.step}:{spec.execution}:{spec.branch}:{attempt}"))


async def _keep_lease(lease: Any, owner: asyncio.Task) -> None:
    while True:
        await asyncio.sleep(LEASE_SECONDS / 3)
        try:
            await lease.reacquire()
        except LockError:
            # The lease is gone (Redis restarted, or this loop stalled past
            # it). Take it again — or, if another executor has the run now,
            # stop this one: two must never run the same pipeline.
            if not await lease.acquire():
                logger.error("pipeline_lease_lost key=%s — stopping this executor", lease.name)
                owner.cancel()
                return
        except Exception:
            logger.warning("pipeline_lease_renew_failed key=%s", lease.name, exc_info=True)


def _session() -> Any:
    return tasks.infra._get_session_factory()()


# ── A step's child run ───────────────────────────────────────


async def _step_floor(db: Any, run: Run) -> dict | None:
    """The guardrails a step keeps at least (runs.guard_floor): the
    multi-step agent's own, plus what was handed to it; tainted when it was,
    or when an earlier step read content that looked like a prompt injection
    (its answer goes on into the next steps' tasks)."""
    from app.core import guardrails
    inherited = run.guard_floor or {}
    own = (await db.execute(select(Agent.guardrails).where(Agent.id == run.agent_id))).scalar_one_or_none()
    config = guardrails.strictest(own, inherited.get("config"))
    tainted_by = inherited.get("tainted_by")
    if not tainted_by:
        events = (await db.execute(select(Run.guardrail_events).where(
            Run.parent_run_id == run.id, Run.pipeline_step.is_not(None)))).scalars()
        for evs in events:
            hit = next((e for e in evs or [] if e.get("check") == "injection"
                        and e.get("direction") == "tool_result"), None)
            if hit:
                tainted_by = f"an earlier step ({hit.get('tool') or 'a tool'})"
                break
    if not guardrails.is_active(config) and not tainted_by:
        return None
    return {"config": config, "tainted_by": tainted_by}


async def _child_to_run(run: Run, spec: ChildSpec) -> tuple[str, bool]:
    """The child run to use for *spec* and whether it still has to execute."""
    ids = [child_run_id(run.id, spec, attempt) for attempt in range(MAX_CHILD_ATTEMPTS)]
    async with _session() as db:
        existing = {r.id: r for r in (await db.execute(select(Run).where(Run.id.in_(ids)))).scalars()}
        attempt = max((ids.index(i) for i in existing), default=-1)
        current = existing.get(ids[attempt]) if attempt >= 0 else None

        if current is not None and current.status in RunStatus.TERMINAL:
            return current.id, False
        if current is not None and current.status == RunStatus.PENDING:
            return current.id, True
        if current is not None:
            # Left unfinished by a worker that died (this task holds the run's
            # lease, so nothing else is executing it). It can't be continued:
            # give back what it reserved and start over under the next id.
            await tasks.credits._refund_run_reservation(db, current)
            current.status = RunStatus.TIMEOUT
            current.resume_state = None
            current.error_message = "Run orphaned (worker ended); the step was retried"
            current.completed_at = datetime.now(timezone.utc)
            logger.warning("pipeline_child_orphaned run=%s child=%s", run.id, current.id)
            if attempt + 1 >= MAX_CHILD_ATTEMPTS:
                await db.commit()
                return current.id, False

        research = spec.research
        floor = await _step_floor(db, run)
        child = Run(
            id=ids[attempt + 1],
            agent_id=spec.agent_id,
            user_id=run.user_id,
            task=spec.task,
            status=RunStatus.PENDING,
            parent_run_id=run.id,
            root_run_id=run.root_run_id or run.id,
            depth=(run.depth or 0) + 1,
            pipeline_step=spec.step,
            origin=tasks.inherit_origin(run.origin),
            mode="research" if research else "standard",
            research={"depth": research.get("depth", "quick"), "include_kb": True} if research else None,
            guard_floor=floor,
        )
        db.add(child)
        await db.commit()
        return child.id, True


async def _run_child(run: Run, redis_conn: aioredis.Redis, spec: ChildSpec,
                     deadline_at: float | None = None) -> ChildResult:
    # Stopped: no further step starts (core/run_cancel).
    if await run_cancel.requested(run.id):
        raise run_cancel.RunCancelled()
    # Called as a sub-agent: the steps share its caller's deadline
    # (core/collaboration.py). Too little left: the step doesn't start.
    if deadline_at is not None and deadline_at - time.time() < MIN_STEP_SECONDS:
        return ChildResult(status=str(RunStatus.TIMEOUT), result=None, credits=0, cost=0.0, output=None,
                           error_message="Out of time: the agent that called this one needs its answer now")
    child_id, pending = await _child_to_run(run, spec)
    if pending:
        await tasks.agent_run._execute_inner(child_id, redis_conn, deadline_at=deadline_at)
    async with _session() as db:
        row = (await db.execute(
            select(Run.status, Run.result, Run.error_message, Run.credits_used, Run.total_cost, Run.output)
            .where(Run.id == child_id)
        )).one()
    return ChildResult(status=str(row.status), result=row.result, error_message=row.error_message,
                       credits=row.credits_used or 0, cost=float(row.total_cost or 0),
                       output=row.output if isinstance(row.output, dict) else None)


# ── The run ──────────────────────────────────────────────────


def _progress(run: Run, state: dict) -> dict:
    """Run.pipeline with the totals of *state* (the graph's state), and which
    steps were skipped (for the run's page)."""
    skipped = sorted(int(n) for n, is_skipped in (state.get("skipped") or {}).items() if is_skipped)
    return {**(run.pipeline or {}), "credits": state.get("credits", 0), "cost": state.get("cost", 0.0),
            "skipped": skipped}


async def execute(
    run_id: str, redis_conn: aioredis.Redis, *,
    chat_message_id: str | None = None, allow_suspend: bool = False, deadline_at: float | None = None,
) -> None:
    """Take the run of a multi-step agent as far as it goes: to its end, or to
    a step that waits for approval. Safe to call again at any point.

    deadline_at: called as a sub-agent, when its caller needs the answer by
    (core/collaboration.py): every step's run ends by then, and a step that
    can't start in time fails as timed out — instead of the whole run being
    cancelled by its caller and left running."""
    emit = tasks.infra._make_emit(redis_conn, run_id)

    lease = redis_conn.lock(lease_key(run_id), timeout=LEASE_SECONDS, blocking=False)
    waited = 0.0
    while not await lease.acquire():
        if waited >= LEASE_WAIT_SECONDS:
            logger.info("pipeline_execute_skipped run=%s reason=already_running", run_id)
            return
        await asyncio.sleep(0.5)
        waited += 0.5
    keeper = asyncio.create_task(_keep_lease(lease, asyncio.current_task()))
    try:
        await redis_conn.delete(_resume_queued_key(run_id))
        async with _session() as db:
            row = (await db.execute(
                select(Run, Agent, User)
                .join(Agent, Run.agent_id == Agent.id).join(User, Run.user_id == User.id)
                .where(Run.id == run_id)
            )).one_or_none()
        if row is None:
            return
        run, agent, user = row
        if run.status in RunStatus.TERMINAL or run.status == RunStatus.WAITING_APPROVAL:
            return  # ended, or paused, while this task waited for the lease
        try:
            await _advance(run, agent, user, redis_conn, emit, chat_message_id, allow_suspend, deadline_at)
        except run_cancel.RunCancelled:
            await _end(run, agent, user, redis_conn, emit, chat_message_id,
                       status=RunStatus.CANCELLED, error="Stopped", state={})
        except RETRYABLE:
            # Still RUNNING: the retry (or the sweep) continues from the checkpoint.
            logger.warning("pipeline_interrupted run=%s", run_id, exc_info=True)
            raise
        except Exception:
            logger.exception("pipeline_uncaught_error run=%s", run_id)
            try:
                await _end(run, agent, user, redis_conn, emit, chat_message_id,
                           status=RunStatus.ERROR, error=CRASHED, state={})
            except Exception:
                logger.exception("pipeline_cleanup_failed run=%s", run_id)
            raise
    finally:
        keeper.cancel()
        with contextlib.suppress(Exception):
            await lease.release()


async def _advance(
    run: Run, agent: Agent, user: User, redis_conn: aioredis.Redis, emit: Any,
    chat_message_id: str | None, allow_suspend: bool, deadline_at: float | None = None,
) -> None:
    # The run follows the steps it started with, whatever is done to the agent later.
    if not run.pipeline:
        steps = [dict(step) for step in agent.pipeline or []]
        if not steps or not await _steps_allowed(agent, steps):
            await _end(run, agent, user, redis_conn, emit, chat_message_id,
                       status=RunStatus.ERROR, error=INVALID_STEPS, state={})
            return
        run.pipeline = {"steps": steps, "current_step": 0, "total_steps": len(steps), "credits": 0, "cost": 0.0}
    steps = run.pipeline["steps"]

    now = datetime.now(timezone.utc)
    async with _session() as db:
        started = (await db.execute(
            update(Run).where(Run.id == run.id, Run.status.not_in(RunStatus.TERMINAL)).values(
                status=RunStatus.RUNNING, mode=MODE, pipeline=run.pipeline,
                started_at=func.coalesce(Run.started_at, now),
                # For the stuck-run reaper: this run lives as long as its steps may take.
                timeout_at=now + timedelta(milliseconds=pipeline_graph.WALL_BUDGET_MS),
            ).returning(Run.id)
        )).first()
        await db.commit()
    if started is None:
        # Stopped (POST /runs/{id}/cancel) while it waited to start: no step runs.
        logger.info("pipeline_skipped run=%s reason=stopped_before_start", run.id)
        return
    run.started_at = run.started_at or now
    await emit("status_change", {"status": "running"})

    async def progress(event: str, data: dict) -> None:
        await emit("pipeline_progress", {"event": event, **{k: data[k] for k in PROGRESS_FIELDS if k in data}})

    async def set_current_step(number: int) -> None:
        # Only this executor writes Run.pipeline (it holds the run's lease).
        run.pipeline = {**run.pipeline, "current_step": number}
        async with _session() as db:
            await db.execute(update(Run).where(Run.id == run.id).values(pipeline=run.pipeline))
            await db.commit()

    deps = pipeline_graph.Deps(
        run_child=lambda spec: _run_child(run, redis_conn, spec, deadline_at),
        emit=progress,
        set_current_step=set_current_step,
        now_ms=lambda: tasks.infra._now_ms(),
        agent_names=await _agent_names(steps),
    )
    graph = pipeline_graph.build(steps, deps).compile(checkpointer=await checkpointer.get_saver())
    # Every step is one graph step; the graph's own limit only backs up
    # MAX_EXECUTIONS (it restarts with each resume, the state's count doesn't).
    config = {"configurable": {"thread_id": run.id}, "recursion_limit": pipeline_graph.MAX_EXECUTIONS + 10}

    snapshot = await graph.aget_state(config)
    if snapshot.interrupts:
        # Stopped at an approval step: continue only with a decision.
        request = snapshot.interrupts[0].value
        decided = await _approval_decision(run.id, request)
        if decided is None:
            await _pause(run, agent, user, redis_conn, emit, chat_message_id, allow_suspend, request, snapshot.values)
            return
        logger.info("pipeline_resumed run=%s approval=%s", run.id, decided["decision"])
        graph_input: Any = Command(resume=decided)
    elif snapshot.next:
        logger.info("pipeline_resumed run=%s at=%s", run.id, ",".join(snapshot.next))
        graph_input = None
    elif snapshot.created_at:
        # The graph had ended; only the outcome wasn't recorded.
        await _finalize(run, agent, user, redis_conn, emit, chat_message_id, snapshot.values)
        return
    else:
        graph_input = pipeline_graph.initial_state(steps, run.task)

    state = await graph.ainvoke(graph_input, config, durability="sync")
    if await run_cancel.requested(run.id):
        # Stopped while a step ran: that step ended as cancelled, so did the run.
        await _end(run, agent, user, redis_conn, emit, chat_message_id,
                   status=RunStatus.CANCELLED, error="Stopped", state=state)
        return
    interrupts = state.get("__interrupt__")
    if interrupts:
        await _pause(run, agent, user, redis_conn, emit, chat_message_id, allow_suspend, interrupts[0].value, state)
        return
    await _finalize(run, agent, user, redis_conn, emit, chat_message_id, state)


async def _agent_names(steps: list[dict]) -> dict[str, str]:
    """Names of the agents the steps run (a parallel step labels its results with them)."""
    wanted = {b["agent_id"] for step in steps for b in step.get("branches") or [] if b.get("agent_id")}
    if not wanted:
        return {}
    async with _session() as db:
        return dict((await db.execute(select(Agent.id, Agent.name).where(Agent.id.in_(wanted)))).all())


async def _steps_allowed(agent: Agent, steps: list[dict]) -> bool:
    """Every agent the steps name belongs with this agent: same owner, same
    organisation (or none), active, and single-step. Checked when a run starts
    — a run can begin from places that never saw the steps being saved — so a
    step can't reach an agent (its prompt, tools, knowledge) of someone else."""
    wanted: set[str] = set()
    for step in steps:
        if step.get("agent_id"):
            wanted.add(step["agent_id"])
        wanted.update(b["agent_id"] for b in step.get("branches") or [] if b.get("agent_id"))
    if not wanted:
        return True
    from app.core.agent_access import step_space
    async with _session() as db:
        allowed = (await db.execute(
            select(func.count()).select_from(Agent).where(
                Agent.id.in_(wanted), step_space(agent.user_id, agent.org_id),
                Agent.is_active.is_(True), Agent.pipeline.is_(None),
            )
        )).scalar_one()
    return allowed == len(wanted)


async def _finalize(
    run: Run, agent: Agent, user: User, redis_conn: aioredis.Redis, emit: Any,
    chat_message_id: str | None, state: dict,
) -> None:
    failure = state.get("failure")
    if failure:
        await _end(run, agent, user, redis_conn, emit, chat_message_id,
                   status=failure["status"], error=failure["message"], state=state)
        return
    result = state.get("results", {}).get(str(state.get("last_step")), "")
    await _end(run, agent, user, redis_conn, emit, chat_message_id,
               status=RunStatus.SUCCESS, result=result, state=state)


async def _end(
    run: Run, agent: Agent, user: User, redis_conn: aioredis.Redis, emit: Any,
    chat_message_id: str | None, *, status: str, state: dict, result: str | None = None, error: str | None = None,
) -> None:
    """Record the outcome on the run and finish it like any other run."""
    from app.models.chat import ChatMessage

    async with _session() as db:
        current = (await db.execute(select(Run).where(Run.id == run.id))).scalar_one()
        if current.status in RunStatus.TERMINAL:
            return  # ended meanwhile (the sweep gave up on it, the reaper)
        now = datetime.now(timezone.utc)
        current.status = status
        current.result = result
        current.error_message = error
        current.resume_state = None
        current.pipeline = _progress(current, state)
        current.completed_at = now
        if current.started_at:
            current.duration_ms = int((now - current.started_at).total_seconds() * 1000)
        # A chat turn's reply, whichever task ends the run.
        if not chat_message_id:
            chat_message_id = (await db.execute(
                select(ChatMessage.id).where(ChatMessage.run_id == run.id).limit(1))).scalar_one_or_none()
        done = {"status": str(status), "result": result if status == RunStatus.SUCCESS else (error or "")}
        await tasks.run_finish._finish_run(
            db, current, agent, user, redis_conn, emit,
            done_event=done, chat_message_id=chat_message_id,
            agent_stats_success=status == RunStatus.SUCCESS, user_upload_paths=[],
            # The steps' agents remember their own work; a reply's cost is the steps'.
            chat_cost=Decimal(str(current.pipeline.get("cost", 0))),
        )


# ── Approval steps ───────────────────────────────────────────


async def _approval_decision(run_id: str, request: dict) -> dict | None:
    """{"decision": approved / rejected / expired, "note": what the reviewer
    wrote}, or None while nobody has decided."""
    async with _session() as db:
        row = (await db.execute(
            select(ApprovalRequest.status, ApprovalRequest.comment)
            .where(ApprovalRequest.id == approval_id(run_id, request))
        )).one_or_none()
    if row is None or row.status == ApprovalStatus.PENDING:
        return None
    return {"decision": row.status, "note": row.comment}


async def _pause(
    run: Run, agent: Agent, user: User, redis_conn: aioredis.Redis, emit: Any,
    chat_message_id: str | None, allow_suspend: bool, request: dict, state: dict,
) -> None:
    """Put the run in WAITING_APPROVAL with the step's approval request — in
    one transaction, so a decision can't arrive for a run that isn't paused.
    Safe to repeat: the request has a fixed id."""
    if not allow_suspend:
        await _end(run, agent, user, redis_conn, emit, chat_message_id,
                   status=RunStatus.ERROR, error=NEEDS_APPROVER, state=state)
        return

    request_id = approval_id(run.id, request)
    message = str(request["message"])
    tool_input = {"message": message, "agent_name": agent.name}
    async with _session() as db:
        created = (await db.execute(
            select(ApprovalRequest.id).where(ApprovalRequest.id == request_id))).scalar_one_or_none() is None
        notification: Notification | None = None
        for_managers = False
        if created:
            from app.core.agent_access import approval_for_managers
            # Someone who only uses the agent doesn't approve its approval step (docs/ORG_PLAN.md F7).
            for_managers = await approval_for_managers(db, run.user_id, agent)
            db.add(ApprovalRequest(
                id=request_id, run_id=run.id, user_id=run.user_id, agent_id=agent.id, step=request["step"],
                tool_name=APPROVAL_TOOL, tool_input=tool_input, timeout_seconds=request["timeout_seconds"],
                for_managers=for_managers,
            ))
            notification = Notification(
                user_id=run.user_id, agent_id=agent.id, run_id=run.id,
                event="approval_waiting" if for_managers else "approval_needed",
                title=f"{'Waiting for approval' if for_managers else 'Approval needed'}: {agent.name}",
                body=message[:500], link=None if for_managers else f"/approvals/{request_id}",
            )
            db.add(notification)
        await db.execute(
            update(Run).where(Run.id == run.id, Run.status.not_in(RunStatus.TERMINAL)).values(
                status=RunStatus.WAITING_APPROVAL,
                # What tasks.run_prepare._claim_paused_run reads to resume the run.
                resume_state={"pipeline": True, "pending": {"approval_id": request_id}},
                pipeline=_progress(run, state),
            )
        )
        await db.commit()
        if not created:
            return

        logger.info("pipeline_paused run=%s step=%s approval=%s", run.id, request["step"], request_id)
        await emit("status_change", {"status": RunStatus.WAITING_APPROVAL})
        # Without the message: this channel also feeds public streams (a
        # widget), and the message quotes earlier steps. Who may decide reads
        # it from the approval request itself.
        await emit("approval_needed", {
            "approval_id": request_id, "step": request["step"], "tool": APPROVAL_TOOL,
            "input": {}, "timeout_seconds": request["timeout_seconds"],
        })
        if for_managers:
            await tasks.notifications._notify_managers(db, run, agent, approval_id=request_id, tool_name=APPROVAL_TOOL,
                                         title=f"Approval needed: {agent.name}", body=message[:200])
        else:
            await tasks.notifications._notify_approval_needed(
                db, user_id=run.user_id, agent_name=agent.name, run_id=run.id,
                approval_id=request_id, tool_name=APPROVAL_TOOL, notification_id=notification.id,
                title=notification.title, body=message[:200],
            )


# ── Housekeeping ─────────────────────────────────────────────


def stale_candidates() -> Any:
    """Runs of multi-step agents that should have an executor (the sweep
    checks the lease): RUNNING, or PENDING for a while."""
    # Not a run another run is waiting on inline (an agent delegating to this
    # one): when its caller's worker died there is nobody left to hand it to.
    return (
        Run.agent_id.in_(select(Agent.id).where(Agent.pipeline.is_not(None)))
        & Run.pipeline_step.is_(None) & Run.parent_run_id.is_(None)
        & or_(
            (Run.status == RunStatus.RUNNING) & (Run.mode == MODE),
            (Run.status == RunStatus.PENDING)
            & (Run.created_at < func.now() - func.make_interval(0, 0, 0, 0, 0, 0, PENDING_STALE_SECONDS)),
        )
    )


async def resume_stale(redis_conn: aioredis.Redis) -> int:
    """Re-enqueue runs of multi-step agents nobody is executing (their worker
    died, the task hit its time limit, or it failed before it began).
    Returns how many were enqueued."""
    async with _session() as db:
        ids = (await db.execute(select(Run.id).where(stale_candidates()).limit(200))).scalars().all()

    enqueued = 0
    for run_id in ids:
        if await redis_conn.exists(lease_key(run_id)):
            continue
        if not await redis_conn.set(_resume_queued_key(run_id), "1", nx=True, ex=RESUME_SPACING_SECONDS):
            continue
        counter = f"pipeline_run:{run_id}:resumes"
        resumes = await redis_conn.incr(counter)
        await redis_conn.expire(counter, 86400)
        if resumes > MAX_RESUMES:
            await _give_up(run_id, redis_conn)
            continue
        await asyncio.to_thread(tasks.run_agent_task.delay, run_id)
        enqueued += 1
    if enqueued:
        logger.warning("stale_pipeline_runs_resumed count=%d", enqueued)
    return enqueued


async def _give_up(run_id: str, redis_conn: aioredis.Redis) -> None:
    async with _session() as db:
        row = (await db.execute(
            select(Run, Agent, User)
            .join(Agent, Run.agent_id == Agent.id).join(User, Run.user_id == User.id)
            .where(Run.id == run_id)
        )).one_or_none()
    if row is None:
        return
    run, agent, user = row
    logger.error("pipeline_resume_gave_up run=%s", run_id)
    await _end(run, agent, user, redis_conn, tasks.infra._make_emit(redis_conn, run_id), None,
               status=RunStatus.ERROR, error="The run could not be continued after its worker stopped",
               state={"credits": (run.pipeline or {}).get("credits", 0), "cost": (run.pipeline or {}).get("cost", 0.0)})


async def prune_checkpoints() -> int:
    """Delete the saved step state of runs that ended a while ago."""
    saver = await checkpointer.get_saver()
    thread_ids = await checkpointer.finished_threads(CHECKPOINT_RETENTION_DAYS)
    for thread_id in thread_ids:
        await saver.adelete_thread(thread_id)
    return len(thread_ids)
