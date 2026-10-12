"""Run a workflow as a checkpointed graph (WORKFLOW_ENGINE=langgraph).

The graph (core/workflow_graph.py) saves its state in Postgres after every
step, under the workflow run's id. `execute` is safe to call again for the same
run — a redelivered or re-enqueued task: it continues at the step the run was
on, and finished steps are neither run nor charged again.

Two things make that hold:

- One executor per run. A lease in Redis (`lock:workflow_run:<id>`, kept alive
  while the task runs) is held from start to finish; a second task for the
  same run leaves at once. The lease ends with the task or, if the process
  dies, after LEASE_SECONDS — then `resume_stale` re-enqueues the run.
- A step's agent run has an id derived from (workflow run, step, execution,
  branch, attempt). A step that runs again finds the run it already made:
  finished → its result is reused; never started → it runs; left RUNNING by a
  dead worker → its credits are refunded and the next attempt runs instead.

An approval step pauses the run: the graph stops with the request, the run
becomes WAITING_APPROVAL and the task ends — nothing is held while a person
decides. A decision (api/v1/approvals.py) or its expiry
(tasks.process_paused_runs) enqueues the run again and it continues from there.

The run follows the steps it started with (WorkflowRun.steps), whatever is
done to the workflow while it is paused or being resumed.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

import psycopg
import psycopg_pool
import redis.asyncio as aioredis
import redis.exceptions
import sqlalchemy.exc
from langgraph.types import Command
from redis.exceptions import LockError
from sqlalchemy import func, or_, select, update

from app.core import checkpointer, workflow_graph
from app.core.workflow_graph import ChildResult, ChildSpec
from app.models.approval_request import WORKFLOW_APPROVAL_TOOL, ApprovalRequest, ApprovalStatus
from app.models.notification import Notification
from app.models.run import Run, RunStatus
from app.models.workflow import Workflow
from app.models.workflow_run import WorkflowRun
from app.workers import tasks

logger = logging.getLogger(__name__)

ENGINE = "langgraph"
LEASE_SECONDS = 90
# Attempts at one agent run of a step when the worker keeps dying inside it.
MAX_CHILD_ATTEMPTS = 3
# A run left without an executor is re-enqueued at most this often (its task
# may simply be waiting in the queue), and this many times before it is failed.
RESUME_SPACING_SECONDS = 600
MAX_RESUMES = 5
CHECKPOINT_RETENTION_DAYS = 7
# A PENDING run this old with no executor lost its task (it failed before
# taking the lease): resume_stale enqueues it again.
PENDING_STALE_SECONDS = 300
# A lost database / Redis connection, not a fault of the workflow: the run
# stays RUNNING and continues from its last checkpoint — on the task's retry
# (run_workflow's autoretry_for) or when resume_stale enqueues it again.
RETRYABLE = (
    ConnectionError, OSError,
    sqlalchemy.exc.OperationalError, sqlalchemy.exc.InterfaceError,
    psycopg.OperationalError, psycopg_pool.PoolTimeout,
    redis.exceptions.ConnectionError, redis.exceptions.TimeoutError,
)

_CHILD_NAMESPACE = uuid.UUID("6f1c2f0e-6c1b-4d3a-9b53-2f6f0c5d9a41")


def lease_key(workflow_run_id: str) -> str:
    return f"lock:workflow_run:{workflow_run_id}"


def approval_id(workflow_run_id: str, request: dict) -> str:
    """The approval request of one execution of an approval step."""
    return str(uuid.uuid5(
        _CHILD_NAMESPACE, f"{workflow_run_id}:approval:{request['step']}:{request['execution']}"))


def child_run_id(workflow_run_id: str, spec: ChildSpec, attempt: int) -> str:
    return str(uuid.uuid5(
        _CHILD_NAMESPACE, f"{workflow_run_id}:{spec.step}:{spec.execution}:{spec.branch}:{attempt}"))


def _resume_queued_key(workflow_run_id: str) -> str:
    return f"workflow_run:{workflow_run_id}:resume_queued"


async def _keep_lease(lease: Any, owner: asyncio.Task) -> None:
    while True:
        await asyncio.sleep(LEASE_SECONDS / 3)
        try:
            await lease.reacquire()
        except LockError:
            # The lease is gone (Redis restarted, or this loop stalled past
            # it). Take it again — or, if another executor has the run now,
            # stop this one: two must never run the same workflow.
            if not await lease.acquire():
                logger.error("workflow_lease_lost key=%s — stopping this executor", lease.name)
                owner.cancel()
                return
        except Exception:
            logger.warning("workflow_lease_renew_failed key=%s", lease.name, exc_info=True)


# ── A step's agent run ───────────────────────────────────────


async def _child_to_run(wf_run: WorkflowRun, spec: ChildSpec) -> tuple[str, bool]:
    """The run to use for *spec* and whether it still has to execute."""
    ids = [child_run_id(wf_run.id, spec, attempt) for attempt in range(MAX_CHILD_ATTEMPTS)]
    async with tasks._get_session_factory()() as db:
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
            await tasks._refund_run_reservation(db, current)
            current.status = RunStatus.TIMEOUT
            current.resume_state = None
            current.error_message = "Run orphaned (worker ended); the workflow step was retried"
            current.completed_at = datetime.now(timezone.utc)
            logger.warning("workflow_child_orphaned workflow_run=%s run=%s", wf_run.id, current.id)
            if attempt + 1 >= MAX_CHILD_ATTEMPTS:
                await db.commit()
                return current.id, False

        research = spec.research
        child = Run(
            id=ids[attempt + 1],
            agent_id=spec.agent_id,
            user_id=wf_run.user_id,
            task=spec.task,
            status=RunStatus.PENDING,
            workflow_run_id=wf_run.id,
            workflow_step=spec.step,
            mode="research" if research else "standard",
            research={"depth": research.get("depth", "quick"), "include_kb": True} if research else None,
        )
        db.add(child)
        await db.commit()
        return child.id, True


async def _run_child(wf_run: WorkflowRun, redis_conn: aioredis.Redis, spec: ChildSpec) -> ChildResult:
    run_id, pending = await _child_to_run(wf_run, spec)
    if pending:
        await tasks._execute_inner(run_id, redis_conn)
    async with tasks._get_session_factory()() as db:
        row = (await db.execute(
            select(Run.status, Run.result, Run.error_message, Run.credits_used, Run.total_cost)
            .where(Run.id == run_id)
        )).one()
    return ChildResult(status=str(row.status), result=row.result, error_message=row.error_message,
                       credits=row.credits_used or 0, cost=float(row.total_cost or 0))


# ── The workflow run ─────────────────────────────────────────


async def _finish(workflow_run_id: str, **values: Any) -> None:
    async with tasks._get_session_factory()() as db:
        wf_run = (await db.execute(select(WorkflowRun).where(WorkflowRun.id == workflow_run_id))).scalar_one()
        now = datetime.now(timezone.utc)
        for key, value in values.items():
            setattr(wf_run, key, value)
        wf_run.completed_at = now
        if wf_run.started_at:
            wf_run.duration_ms = int((now - wf_run.started_at).total_seconds() * 1000)
        await db.commit()


async def _finalize(wf_run: WorkflowRun, state: dict, emit: Any) -> None:
    totals = {"total_credits_used": state.get("credits", 0), "total_cost": state.get("cost", 0.0)}
    failure = state.get("failure")
    if failure:
        await _finish(wf_run.id, status=failure["status"], error_message=failure["message"], **totals)
        await emit("done", {"status": failure["status"], "result": failure["message"]})
        return
    result = state.get("results", {}).get(str(state.get("last_step")), "")
    await _finish(wf_run.id, status=RunStatus.SUCCESS, result=result, **totals)
    await emit("done", {"status": "success", "result": result[:1000]})


async def execute(workflow_run_id: str, redis_conn: aioredis.Redis) -> None:
    """Run the workflow run until it ends or pauses, from the start or from
    where it stopped."""
    channel = f"workflow_run:{workflow_run_id}"

    async def emit(event: str, data: dict) -> None:
        await tasks._publish(redis_conn, channel, event, data)

    async with tasks._get_session_factory()() as db:
        wf_run = (await db.execute(select(WorkflowRun).where(WorkflowRun.id == workflow_run_id))).scalar_one_or_none()
        if not wf_run:
            return
        if wf_run.status in RunStatus.TERMINAL:
            logger.info("workflow_execute_skipped workflow_run=%s status=%s", workflow_run_id, wf_run.status)
            await emit("done", {"status": str(wf_run.status), "result": wf_run.error_message or ""})
            return
        workflow = (await db.execute(select(Workflow).where(Workflow.id == wf_run.workflow_id))).scalar_one_or_none()

    lease = redis_conn.lock(lease_key(workflow_run_id), timeout=LEASE_SECONDS, blocking=False)
    if not await lease.acquire():
        logger.info("workflow_execute_skipped workflow_run=%s reason=already_running", workflow_run_id)
        return
    keeper = asyncio.create_task(_keep_lease(lease, asyncio.current_task()))
    try:
        await redis_conn.delete(_resume_queued_key(workflow_run_id))
        if not workflow:
            await _finish(workflow_run_id, status=RunStatus.ERROR, error_message="Workflow definition not found")
            await emit("done", {"status": "error", "result": "Workflow not found"})
            return
        await _advance(wf_run, workflow, redis_conn, emit)
    except RETRYABLE:
        # Still RUNNING: the retry (or resume_stale) continues from the checkpoint.
        logger.warning("workflow_interrupted workflow_run=%s", workflow_run_id, exc_info=True)
        raise
    except Exception:
        logger.exception("workflow_uncaught_error workflow_run=%s", workflow_run_id)
        try:
            await _finish(workflow_run_id, status=RunStatus.ERROR,
                          error_message="Workflow worker crashed; see server logs")
            await emit("done", {"status": "error", "result": "Workflow worker crashed; see server logs"})
        except Exception:
            logger.exception("workflow_cleanup_failed workflow_run=%s", workflow_run_id)
        raise
    finally:
        keeper.cancel()
        with contextlib.suppress(Exception):
            await lease.release()


async def _advance(wf_run: WorkflowRun, workflow: Workflow, redis_conn: aioredis.Redis, emit: Any) -> None:
    steps = wf_run.steps or workflow.steps

    async def set_current_step(number: int) -> None:
        async with tasks._get_session_factory()() as db:
            await db.execute(update(WorkflowRun).where(WorkflowRun.id == wf_run.id).values(current_step=number))
            await db.commit()

    deps = workflow_graph.Deps(
        run_child=lambda spec: _run_child(wf_run, redis_conn, spec),
        emit=emit,
        set_current_step=set_current_step,
        resolve=tasks._resolve_template,
        evaluate=tasks._evaluate_condition,
        now_ms=lambda: tasks._now_ms(),
    )
    graph = workflow_graph.build(steps, deps).compile(checkpointer=await checkpointer.get_saver())
    # Every step is one graph step; the graph's own limit only backs up
    # MAX_EXECUTIONS (it restarts with each resume, the state's count doesn't).
    config = {"configurable": {"thread_id": wf_run.id}, "recursion_limit": workflow_graph.MAX_EXECUTIONS + 10}

    snapshot = await graph.aget_state(config)
    if snapshot.interrupts:
        # Stopped at an approval step: continue only with a decision.
        request = snapshot.interrupts[0].value
        decision = await _approval_decision(wf_run.id, request)
        if decision is None:
            await _pause(wf_run, workflow, request, emit)
            return
        logger.info("workflow_resumed workflow_run=%s approval=%s", wf_run.id, decision)
        graph_input: Any = Command(resume=decision)
    elif snapshot.next:
        logger.info("workflow_resumed workflow_run=%s at=%s", wf_run.id, ",".join(snapshot.next))
        graph_input = None
    elif snapshot.created_at:
        # The graph had ended; only the outcome wasn't recorded.
        await _finalize(wf_run, snapshot.values, emit)
        return
    else:
        graph_input = workflow_graph.initial_state(steps, wf_run.input)

    async with tasks._get_session_factory()() as db:
        await db.execute(
            update(WorkflowRun)
            .where(WorkflowRun.id == wf_run.id,
                   WorkflowRun.status.in_((RunStatus.PENDING, RunStatus.WAITING_APPROVAL)))
            .values(status=RunStatus.RUNNING, started_at=func.coalesce(WorkflowRun.started_at, func.now()))
        )
        await db.commit()
    await emit("status_change", {"status": "running"})

    state = await graph.ainvoke(graph_input, config, durability="sync")
    interrupts = state.get("__interrupt__")
    if interrupts:
        await _pause(wf_run, workflow, interrupts[0].value, emit)
        return
    await _finalize(wf_run, state, emit)


# ── Approval steps ───────────────────────────────────────────


async def _approval_decision(workflow_run_id: str, request: dict) -> str | None:
    """approved / rejected / expired, or None while nobody has decided."""
    async with tasks._get_session_factory()() as db:
        status = (await db.execute(
            select(ApprovalRequest.status).where(ApprovalRequest.id == approval_id(workflow_run_id, request))
        )).scalar_one_or_none()
    return None if status in (None, ApprovalStatus.PENDING) else status


async def _pause(wf_run: WorkflowRun, workflow: Workflow, request: dict, emit: Any) -> None:
    """Record the approval request and put the run in WAITING_APPROVAL — in one
    transaction, so a decision can't arrive for a run that isn't paused yet.
    Safe to repeat: the request has a fixed id."""
    request_id = approval_id(wf_run.id, request)
    message = str(request["message"])
    title = f"Approval needed: {workflow.name}"
    async with tasks._get_session_factory()() as db:
        created = (await db.execute(
            select(ApprovalRequest.id).where(ApprovalRequest.id == request_id)
        )).scalar_one_or_none() is None
        notification: Notification | None = None
        if created:
            db.add(ApprovalRequest(
                id=request_id, workflow_run_id=wf_run.id, user_id=wf_run.user_id, step=request["step"],
                tool_name=WORKFLOW_APPROVAL_TOOL,
                tool_input={"message": message, "workflow_id": workflow.id, "workflow_name": workflow.name},
                timeout_seconds=request["timeout_seconds"],
            ))
            notification = Notification(user_id=wf_run.user_id, event="approval_needed", title=title,
                                        body=message[:500])
            db.add(notification)
        # (Not a run that was ended meanwhile, e.g. given up by resume_stale.)
        await db.execute(
            update(WorkflowRun)
            .where(WorkflowRun.id == wf_run.id, WorkflowRun.status.not_in(RunStatus.TERMINAL))
            .values(status=RunStatus.WAITING_APPROVAL))
        await db.commit()
        if not created:
            return

        logger.info("workflow_paused workflow_run=%s step=%s approval=%s", wf_run.id, request["step"], request_id)
        await emit("status_change", {"status": RunStatus.WAITING_APPROVAL})
        await emit("approval_needed", {
            "approval_id": request_id, "step": request["step"], "message": message,
            "timeout_seconds": request["timeout_seconds"],
        })
        try:
            conn = await tasks._get_redis()
            await tasks._publish(conn, f"user:{wf_run.user_id}", "notification", {
                "id": notification.id, "title": title, "body": message[:500], "event": "approval_needed",
                "run_id": None, "is_read": False, "created_at": datetime.now(timezone.utc).isoformat(),
            })
            await tasks._send_web_push(
                db, wf_run.user_id, title, message[:200], wf_run.id,
                url=f"/approvals/{request_id}", tag=f"approval-{request_id}", require_interaction=True,
            )
        except Exception:
            logger.warning("workflow_approval_notify_failed workflow_run=%s", wf_run.id, exc_info=True)


# ── Housekeeping ─────────────────────────────────────────────


def stale_candidates() -> Any:
    """Runs of this engine that should have an executor (resume_stale checks the lease)."""
    return (WorkflowRun.engine == ENGINE) & or_(
        WorkflowRun.status == RunStatus.RUNNING,
        (WorkflowRun.status == RunStatus.PENDING)
        & (WorkflowRun.created_at < func.now() - func.make_interval(0, 0, 0, 0, 0, 0, PENDING_STALE_SECONDS)),
    )


async def resume_stale(redis_conn: aioredis.Redis) -> int:
    """Re-enqueue workflow runs nobody is executing: RUNNING (their worker died
    or the task hit its time limit), or PENDING for a while (their task failed
    before it began). Returns how many were enqueued."""
    async with tasks._get_session_factory()() as db:
        ids = (await db.execute(select(WorkflowRun.id).where(stale_candidates()).limit(200))).scalars().all()

    enqueued = 0
    for workflow_run_id in ids:
        if await redis_conn.exists(lease_key(workflow_run_id)):
            continue
        if not await redis_conn.set(_resume_queued_key(workflow_run_id), "1", nx=True, ex=RESUME_SPACING_SECONDS):
            continue
        counter = f"workflow_run:{workflow_run_id}:resumes"
        resumes = await redis_conn.incr(counter)
        await redis_conn.expire(counter, 86400)
        if resumes > MAX_RESUMES:
            await _finish(workflow_run_id, status=RunStatus.ERROR,
                          error_message="Workflow could not be resumed after its worker stopped")
            await tasks._publish(redis_conn, f"workflow_run:{workflow_run_id}", "done", {
                "status": "error", "result": "Workflow could not be resumed after its worker stopped"})
            logger.error("workflow_resume_gave_up workflow_run=%s", workflow_run_id)
            await tasks._queue_workflow_trace(workflow_run_id)
            continue
        await asyncio.to_thread(tasks.run_workflow_task.delay, workflow_run_id)
        enqueued += 1
    if enqueued:
        logger.warning("stale_workflow_runs_resumed count=%d", enqueued)
    return enqueued


async def prune_checkpoints() -> int:
    """Delete the checkpoints of workflow runs that ended a while ago."""
    saver = await checkpointer.get_saver()
    thread_ids = await checkpointer.finished_threads(CHECKPOINT_RETENTION_DAYS)
    for thread_id in thread_ids:
        await saver.adelete_thread(thread_id)
    return len(thread_ids)
