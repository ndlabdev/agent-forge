"""After a run's engine stops: finishing it (commit, chat message, notifications,
webhooks, traces, agent statistics), failing it, pausing it on an approval.
"""
import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from decimal import Decimal

import redis.asyncio as aioredis
from sqlalchemy import case, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.run_state import EngineSuspended
from app.models.agent import Agent
from app.models.approval_request import ApprovalRequest
from app.models.notification import Notification
from app.models.run import Run, RunStatus
from app.models.user import User
from app.workers.tasks import infra
from app.workers.tasks.chat_history import _finalize_chat_message
from app.workers.tasks.credits import _refund_run_reservation
from app.workers.tasks.notifications import _send_run_notification
from app.workers.tasks.origins import EVAL_ORIGIN
from app.workers.tasks.run_followups import _queue_trace_export
from app.workers.tasks.webhooks import _send_webhook_callback

logger = logging.getLogger(__name__)


async def _finish_run(
    db: AsyncSession,
    run: Run,
    agent: Agent,
    user: User,
    redis_conn: aioredis.Redis,
    emit: Callable[[str, dict], Awaitable[None]],
    *,
    done_event: dict,
    chat_message_id: str | None,
    agent_stats_success: bool | None,
    user_upload_paths: list[str],
    chat_cost: Decimal | None = None,
) -> None:
    """Commit a run that has reached its end (its outcome is already set on
    *run*), tell its subscribers, then do what follows a finished run.

    The run and its chat message are saved in one transaction. Everything after
    `done` is best-effort and never changes the run's outcome.

    agent_stats_success: None leaves the agent's counters alone.
    chat_cost: what the chat turn cost when that isn't the run's own cost (a
        multi-step agent's run costs nothing itself; its steps' runs do).
    """
    # Propagate Run outcome back to the linked ChatMessage + session rollup
    if chat_message_id:
        try:
            await _finalize_chat_message(db, chat_message_id, run, cost=chat_cost)
        except Exception:
            logger.exception("chat_message_finalize_failed run=%s msg=%s", run.id, chat_message_id)

    await db.commit()

    # Emit `done` AFTER commit so any WS subscriber that refetches on this
    # event sees the persisted assistant message content. Previously this
    # was emitted pre-commit and racing chat refetches saw an empty
    # placeholder — the chat UI then appeared blank until manual refresh.
    await emit("done", done_event)

    # Runs made by an eval are measurements: no stats, notifications or webhooks.
    measurement = run.origin == EVAL_ORIGIN
    if agent_stats_success is not None and not measurement:
        await _record_agent_stats(agent.id, agent_stats_success)

    # Clean up user-uploaded files (content already injected into prompt).
    # Tool-generated files must persist for user download.
    if user_upload_paths:
        await asyncio.to_thread(_cleanup_specific_files, user_upload_paths)

    if not measurement:
        # Send notification (decoupled — never fails the run). A batch tells its
        # owner once, when it ends — not once per task.
        if not run.batch_id:
            await _send_run_notification(db, run, agent, user, redis_conn)

        # Queue the webhook callback (decoupled — never fails the run)
        await _send_webhook_callback(db, run, agent, chat_message_id)

    # Trace to the platform collector / the owner's destinations (decoupled).
    await _queue_trace_export(db, run)


async def _abort_paused_run(db: AsyncSession, run: Run, message: str) -> None:
    """Fail a run that was paused for approval and refund its reservation."""
    await _refund_run_reservation(db, run)
    run.status = RunStatus.ERROR
    run.resume_state = None
    run.error_message = message
    run.completed_at = datetime.now(timezone.utc)
    await db.commit()
    logger.warning("paused_run_aborted run=%s reason=%s", run.id, message)


async def _fail_run(
    db: AsyncSession, run: Run, code: str, message: str, *, paused: bool,
) -> None:
    """_fail for a fresh run; for a resumed one also refund its reservation
    (credits were reserved before the pause)."""
    if paused:
        await _abort_paused_run(db, run, f"{code}: {message}")
    else:
        await _fail(db, run, code, message)


def _suspend_run(
    db: AsyncSession, run: Run, agent: Agent, exc: EngineSuspended, *, byok: bool,
    for_managers: bool = False, label: str | None = None,
) -> Notification:
    """Stage the pause: snapshot, partial progress and the approval request.
    *for_managers*: the run is of someone who only uses the agent — its
    managers decide (the caller tells them: _notify_managers) and the run's
    owner is told it waits (docs/ORG_PLAN.md F7). The caller commits — all of
    it lands in one transaction."""
    state = exc.state
    state["byok"] = byok
    ap = exc.approval
    run.status = RunStatus.WAITING_APPROVAL
    run.resume_state = state
    # Show progress so far, including the step awaiting the decision.
    run.steps = [*state["steps"], state["pending"]["step_record"]]
    run.total_tokens = int(state["total_tokens"])
    run.total_cost = float(state["total_cost"])
    run.model_used = state["model"]
    db.add(ApprovalRequest(
        id=ap["id"],
        run_id=run.id,
        user_id=run.user_id,
        agent_id=agent.id,
        step=ap["step"],
        tool_name=ap["tool_name"],
        tool_input=ap["tool_input"],
        timeout_seconds=ap["timeout_seconds"],
        for_managers=for_managers,
    ))
    label = label or ap["tool_name"]  # the tool as people read it (core/tool_label)
    if for_managers:
        notification = Notification(
            user_id=run.user_id, agent_id=agent.id, run_id=run.id, event="approval_waiting",
            title=f"Waiting for approval: {label}"[:200],
            body=f"'{agent.name}' wants to use {label}. Its managers decide; the run goes on once they do."[:500])
    else:
        notification = Notification(
            user_id=run.user_id,
            agent_id=agent.id,
            run_id=run.id,
            event="approval_needed",
            link=f"/approvals/{ap['id']}",
            title=f"Approval needed: {label}"[:200],
            body=f"Agent '{agent.name}' wants to use {label}. Review and approve or reject."[:500],
        )
    db.add(notification)
    return notification


async def _update_agent_stats(db: AsyncSession, agent_id: str, success: bool) -> None:
    """Atomically update total_runs and success_rate using SQL expressions."""
    success_increment = 1 if success else 0
    await db.execute(
        update(Agent)
        .where(Agent.id == agent_id)
        .values(
            last_run_at=func.now(),
            total_runs=Agent.total_runs + 1,
            success_rate=case(
                (Agent.total_runs == 0, 100.0 * success_increment),
                else_=(
                    (Agent.success_rate * Agent.total_runs / 100 + success_increment)
                    / (Agent.total_runs + 1) * 100
                ),
            ),
        )
    )


async def _record_agent_stats(agent_id: str, success: bool) -> None:
    """The agent's run counters in a transaction of their own, committed at
    once. Every run of an agent updates the same row: done inside the run's
    transaction, the row lock was held until the run's final commit, and
    concurrent runs of one agent queued behind each other. Best-effort."""
    try:
        async with infra._get_session_factory()() as stats_db:
            await _update_agent_stats(stats_db, agent_id, success)
            await stats_db.commit()
    except Exception:
        logger.warning("agent_stats_update_failed agent=%s", agent_id, exc_info=True)


async def _fail(db: AsyncSession, run: Run, code: str, message: str) -> None:
    run.status = RunStatus.ERROR
    run.error_message = f"{code}: {message}"
    run.completed_at = datetime.now(timezone.utc)
    await db.commit()


def _cleanup_specific_files(storage_paths: list[str]) -> None:
    """Delete specific files by their relative storage paths."""
    from app.utils.storage import resolve_path

    for rel_path in storage_paths:
        try:
            full_path = resolve_path(rel_path)
            full_path.unlink()
        except FileNotFoundError:
            pass
        except Exception:
            logger.warning("cleanup_file_failed path=%s", rel_path, exc_info=True)
