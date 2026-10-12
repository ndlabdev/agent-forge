import asyncio
from decimal import Decimal
import dataclasses
import json
import logging
import time
import uuid
from types import SimpleNamespace
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone, timedelta
from html import escape as html_escape

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)
from sqlalchemy import case, func, or_, select, text, update, delete
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.config import get_settings
from app.core import guardrails, memory, run_events, run_timing
from app.core.engine import AgentEngine, EngineResult, TIMEOUT_SECONDS
from app.core.run_state import EngineSuspended
from app.core.chunking import chunk_document
from app.core.contextualize import contextualize
from app.core.embeddings import EmbeddingError
from app.core.providers.errors import classify_llm_error, sanitize_error
from app.models.agent import Agent
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.credit_transaction import CreditTransaction
from app.models.agent_webhook import AgentWebhook
from app.models.notification import Notification
from app.models.notification_setting import NotificationSetting
from app.models.organization import Organization
from app.models.run import Run, RunStatus
from app.models.user import User
from app.models.usage_alert import UsageAlert
from app.models.user_api_key import UserApiKey
from app.utils.activity import record_activity
from app.utils.audit import record_audit
from app.utils.crypto import decrypt_api_key_async
from app.utils.email import send_email
from app.workers.celery_app import celery_app
from app.workers.loop import run_async

settings = get_settings()

# Per-loop engine — tasks run on the process's shared loop (workers/loop.py),
# so the engine is built once per process — and rebuilt only if the loop changes, to avoid
# "Future attached to a different loop" errors.
_engine = None
_session_factory = None
_bound_loop_id: int | None = None


_redis_conn: aioredis.Redis | None = None
_redis_bound_loop_id: int | None = None


async def _get_redis() -> aioredis.Redis:
    """Return a Redis connection bound to the current event loop.

    Same loop-rebinding rationale as _get_session_factory: aioredis sockets
    register protocol callbacks on the creating loop and crash when reused
    on a fresh loop. Abandon the old client — GC closes the socket.
    """
    global _redis_conn, _redis_bound_loop_id
    loop_id = id(asyncio.get_running_loop())
    if _redis_bound_loop_id != loop_id:
        _redis_conn = None
        _redis_bound_loop_id = None
    if _redis_conn is None:
        url = settings.REDIS_PUBSUB_URL or settings.REDIS_URL
        _redis_conn = aioredis.Redis.from_url(url, decode_responses=True)
        _redis_bound_loop_id = loop_id
    return _redis_conn


def _get_session_factory() -> async_sessionmaker:
    """Return an async_sessionmaker bound to the current event loop.

    Tasks run on one long-lived loop per process (workers/loop.py), so this
    builds the engine once per process. It still rebuilds when the loop
    changes (a loop that died, tests): engines and their asyncpg protocols
    are loop-bound, and reusing them on another loop fails with "Future
    attached to a different loop" / "Event loop is closed". The pool keeps
    connections between tasks (NullPool behind PgBouncer).
    """
    global _engine, _session_factory, _bound_loop_id
    current_loop_id = id(asyncio.get_running_loop())

    if _bound_loop_id != current_loop_id:
        _engine = None
        _session_factory = None
        _bound_loop_id = None

    if _session_factory is None:
        from sqlalchemy.pool import NullPool
        _engine = create_async_engine(
            settings.DATABASE_URL,
            **({"poolclass": NullPool} if settings.PGBOUNCER_ENABLED else {
                # One loop per process now: connections are reused across
                # tasks instead of a new (SSL + SCRAM) connection per session.
                "pool_size": settings.WORKER_DB_POOL_SIZE,
                "max_overflow": settings.WORKER_DB_MAX_OVERFLOW,
                "pool_pre_ping": True,
                "pool_recycle": 1800,
                "pool_timeout": 30,
            }),
        )
        _session_factory = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)
        _bound_loop_id = current_loop_id

    return _session_factory


async def _publish(conn: aioredis.Redis, channel: str, event: str, data: dict) -> None:
    # run:* channels are numbered and logged so a late WebSocket replays them (core/run_events.py).
    await run_events.publish(conn, channel, event, data)


def _make_emit(conn: aioredis.Redis, run_id: str) -> Callable[[str, dict], Awaitable[None]]:
    async def emit(event: str, data: dict) -> None:
        await _publish(conn, f"run:{run_id}", event, data)
    return emit


@celery_app.task(
    name="run_agent",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    # An approval-enabled (or collaboration) run blocks inline waiting for human
    # input / child runs, so it needs more than the global 600s/660s. The engine
    # caps its own deadline (TIMEOUT_SECONDS + MAX_EXTRA_TIMEOUT_SECONDS = 3000s)
    # below these limits so it always finalizes itself instead of being SIGKILLed
    # and re-queued. Stays under the stuck-run reaper threshold (3900s).
    soft_time_limit=3300,
    time_limit=3540,
)
def run_agent_task(self, run_id: str) -> None:
    from app.core.metrics import task_duration_seconds
    with task_duration_seconds.labels("run_agent").time():
        run_async(_execute(run_id, allow_suspend=True))


@celery_app.task(
    name="resume_agent_run",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    # Same limits as run_agent: a resumed run may fall back to waiting inline
    # or orchestrate a delegation tree.
    soft_time_limit=3300,
    time_limit=3540,
)
def resume_agent_run_task(self, run_id: str) -> None:
    """Continue a run paused on an approval once it is decided or expired.

    Safe to enqueue more than once: only the first task claims the run.
    """
    from app.core.metrics import task_duration_seconds
    with task_duration_seconds.labels("resume_agent_run").time():
        run_async(_execute(run_id, allow_suspend=True, resume=True))


async def _execute(
    run_id: str,
    history: list[dict] | None = None,
    chat_message_id: str | None = None,
    *,
    allow_suspend: bool = False,
    resume: bool = False,
) -> None:
    redis_conn = await _get_redis()
    await _execute_inner(
        run_id, redis_conn, history=history, chat_message_id=chat_message_id,
        allow_suspend=allow_suspend, resume=resume,
    )


async def _execute_inner(
    run_id: str,
    redis_conn: aioredis.Redis,
    history: list[dict] | None = None,
    chat_message_id: str | None = None,
    *,
    allow_suspend: bool = False,
    resume: bool = False,
) -> None:
    """Execute (or resume) one run end to end.

    allow_suspend: the engine may pause the run on a tool approval
        (WAITING_APPROVAL + Run.resume_state) instead of blocking this worker.
        Only top-level runs and chat turns pass True — nested callers
        (workflow steps, delegation children) await the result inline.
    resume: continue a WAITING_APPROVAL run whose approval has been decided
        or has expired. Credits stay reserved across the pause.
    """
    # FIXME(DB-2): this function holds a single AsyncSession for the entire
    # 30s–10min run (LLM calls, tool HTTP, ChromaDB). Mitigated by the
    # connection-pool reduction in Sprint 1 (5+10 per process) and the
    # recommendation to deploy behind PgBouncer. A full split (load+reserve
    # in session A → engine in its own short-lived sessions → finalize in
    # session B) requires refactoring AgentEngine's ~10 DB touchpoints —
    # tracked for a dedicated sprint.
    # Propagate a correlation ID so worker logs join with API request logs.
    # See PRODUCTION_AUDIT REL-8.
    from app.core.logging_config import request_id_var
    request_id_var.set(f"run-{run_id}")
    emit = _make_emit(redis_conn, run_id)

    load_started = time.perf_counter()
    async with _get_session_factory()() as db:
        # Load run + agent + user in a single query to avoid N+1
        result = await db.execute(
            select(Run, Agent, User)
            .outerjoin(Agent, Run.agent_id == Agent.id)
            .outerjoin(User, Run.user_id == User.id)
            .where(Run.id == run_id)
        )
        row = result.one_or_none()
        if not row:
            return
        run, agent, user = row
        # Time-to-first-token phases (core/run_timing.py). A chat turn's timer
        # was started by run_chat_message (it includes loading the history).
        if not resume:
            timer = run_timing.current() if run_timing.current() and run_timing.current().run_id == run.id else run_timing.start(run)
            timer.add("load", time.perf_counter() - load_started)

        if resume:
            decision = await _claim_paused_run(db, run)
            if decision is None:
                return
        elif run.status == RunStatus.WAITING_APPROVAL:
            # A retry of the task that paused this run — only the resume task
            # may continue it.
            logger.info("execute_skipped run=%s status=%s reason=paused", run.id, run.status)
            return

        # Idempotency guard: if a previous attempt of this task already finished
        # the run (success/error/timeout), do NOT re-execute on Celery retry.
        # See PRODUCTION_AUDIT CRIT-REL-2. Without this, an autoretry triggered
        # by a transient ConnectionError AFTER engine.run + credit confirmation
        # would re-deduct credits and re-call the LLM.
        if run.status in RunStatus.TERMINAL:
            logger.info(
                "execute_skipped run=%s status=%s reason=already_terminal",
                run.id, run.status,
            )
            # Re-emit the terminal event so any new WS subscriber sees it
            payload = {"status": str(run.status), "result": run.result or run.error_message or ""}
            await emit("done", payload)
            return

        if not agent or not user:
            await _fail_run(db, run, "SETUP_ERROR", "Agent or user not found", paused=resume)
            await emit("done", {"status": "error", "result": "SETUP_ERROR: Agent or user not found"})
            return

        # Agents are soft-deleted (is_active=False); the row lingers so foreign
        # keys / JSONB references (workflow steps, schedules) don't dangle. Refuse
        # to execute a deleted agent here — this is the shared chokepoint for every
        # path (direct run, workflow step, re-run), so it stays consistent with
        # get_owned_agent, the delegate tool, and the schedule processor, which all
        # treat is_active=False as unavailable. No credits are reserved yet, so this
        # is a clean failure; in a workflow it surfaces as "Step N failed: ...".
        if not agent.is_active:
            await _fail_run(db, run, "AGENT_DELETED", "This agent has been deleted and can no longer run", paused=resume)
            await emit("done", {"status": "error", "result": "AGENT_DELETED: This agent has been deleted"})
            return
        # A run queued before the owner was deactivated/banned must not execute.
        if not user.is_active:
            await _fail_run(db, run, "USER_INACTIVE", "This account is inactive", paused=resume)
            await emit("done", {"status": "error", "result": "USER_INACTIVE: This account is inactive"})
            return

        # A multi-step agent: the run goes through the agent's steps instead of
        # the model loop (workers/pipeline_runner.py). It selects no model and
        # reserves nothing — each step's run pays for itself — and it must not
        # hold this session while its steps run.
        # (run.mode: a run that began as one stays one, even if its agent's
        # steps were removed while it waited for an approval.)
        if agent.pipeline or run.mode == "pipeline":
            if run.pipeline_step is not None:
                # A step may only name a single-step agent (no pipelines in pipelines).
                await _fail_run(db, run, "PIPELINE_NESTED",
                                "A step can't run an agent that has steps of its own", paused=resume)
                await emit("done", {"status": "error", "result": "PIPELINE_NESTED"})
                return
            await db.close()
            from app.workers import pipeline_runner
            await pipeline_runner.execute(
                run.id, redis_conn, chat_message_id=chat_message_id, allow_suspend=allow_suspend,
            )
            return

        # Resolve org for org agents (determines tier + credit pool)
        org: Organization | None = None
        if agent.org_id:
            org_result = await db.execute(
                select(Organization).where(Organization.id == agent.org_id, Organization.is_active == True)  # noqa: E712
            )
            org = org_result.scalar_one_or_none()

        effective_tier = org.tier if org else user.tier

        if resume:
            prepared = await _prepare_resumed_run(db, run, user, org, emit)
        else:
            with run_timing.phase("preflight"):
                prepared = await _prepare_new_run(db, run, agent, user, org, effective_tier, emit)
        if prepared is None:
            return
        model, credit_cost, credit_txn, user_api_key, usage_alert = prepared

        # Check usage alerts (non-blocking) — already done before a pause
        if not user_api_key and not resume:
            try:
                with run_timing.phase("usage_alerts"):
                    await _check_usage_alerts(db, user, usage_alert)
            except Exception:
                logger.debug("usage_alert_check_failed user=%s", user.id, exc_info=True)

        # Remember user-uploaded file paths for cleanup after engine finishes.
        # Tool-generated files are added during execution and must persist.
        user_upload_paths = [
            a.get("storage_path") for a in (run.attachments or [])
            if a.get("storage_path")
        ]

        # A resumed run belongs to the chat turn it was started for.
        if resume and not chat_message_id:
            from app.models.chat import ChatMessage
            chat_message_id = (
                await db.execute(select(ChatMessage.id).where(ChatMessage.run_id == run.id).limit(1))
            ).scalar_one_or_none()

        # Execute engine. Duration is wall-clock from the first start, so a
        # resumed run's duration includes the time it spent paused (as it did
        # when approvals blocked the worker).
        start_ms = int(run.started_at.timestamp() * 1000) if resume and run.started_at else _now_ms()
        suspended: EngineSuspended | None = None
        # Agent counters are updated after the run's commit (_record_agent_stats).
        agent_stats_success: bool | None = None
        try:
            if run.mode == "research":
                from app.core import research
                # Guardrails on the research report: the task in, the report out.
                research_guard = guardrails.RunGuard.create(agent.guardrails)
                if research_guard is not None:
                    research_guard.check_input([run.task])
                engine_result = await research.execute(
                    agent=agent, run=run, model=model, user_api_key=user_api_key, db=db, emit=emit,
                    history=history,
                )
                if research_guard is not None:
                    engine_result = dataclasses.replace(
                        engine_result, result=research_guard.check_output(engine_result.result or ""),
                        guardrail_events=research_guard.events,
                    )
            else:
                engine = AgentEngine()
                engine_result = await engine.run(
                    agent=agent,
                    run=run,
                    user_tier=effective_tier,
                    db=db,
                    emit=emit,
                    user_api_key=user_api_key,
                    history=history,
                    allow_suspend=allow_suspend,
                    resume_state=run.resume_state if resume else None,
                    approval_decision=decision if resume else None,
                )

            # Model credits for the run (none with BYOK) + credits charged per
            # generated image (charged by the tool itself, see image_billing).
            credits_used = (0 if user_api_key else credit_cost) + _tool_credits(engine_result.steps)

            # Merge tool-generated file attachments with user-uploaded ones
            if engine_result.attachments:
                existing = run.attachments or []
                run.attachments = existing + engine_result.attachments

            run.status = RunStatus.SUCCESS
            run.resume_state = None
            run.result = engine_result.result
            run.steps = engine_result.steps
            run.sources = engine_result.sources or None
            run.retrieval_usage = engine_result.retrieval_usage
            run.output = engine_result.output
            run.guardrail_events = engine_result.guardrail_events or None
            run.total_tokens = engine_result.total_tokens
            run.total_cost = engine_result.total_cost
            run.credits_used = credits_used
            run.model_used = engine_result.model_used
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)

            agent_stats_success = True
            await _bump_prompt_template_use(getattr(agent, "prompt_template_id", None))

            # Long-term memory (embedding + row) is written by store_run_memory
            # after the run is committed and `done` is sent: the embedding
            # call — and its retries under a provider rate limit — no longer
            # delays the answer or holds this run's worker slot.

            # Confirm credit reservation on success
            if credit_txn:
                credit_txn.type = "deduction"
                credit_txn.description = f"Agent run (confirmed): {agent.name} ({model})"

            done_event = {"status": "success", "result": engine_result.result}
            logger.info("run_completed run=%s status=success tokens=%d cost=%.6f duration=%dms", run.id, engine_result.total_tokens, engine_result.total_cost, run.duration_ms)

        except EngineSuspended as exc:
            suspended = exc
            approval_notification = _suspend_run(db, run, agent, exc, byok=bool(user_api_key))

        except TimeoutError as exc:
            run.status = RunStatus.TIMEOUT
            run.resume_state = None
            run.error_message = "Task exceeded time limit"
            if getattr(exc, "steps", None):
                run.steps = exc.steps
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)
            agent_stats_success = False
            await _release_credits(db, credit_txn, user, org, credit_cost, run.id)
            done_event = {"status": "timeout", "result": "Task exceeded time limit"}
            logger.warning("run_failed run=%s status=timeout duration=%dms", run.id, run.duration_ms)

        except Exception as exc:
            logger.error("run_failed run=%s error_type=%s", run.id, type(exc).__name__, exc_info=True)
            user_message = sanitize_error(exc, is_byok=bool(user_api_key))
            run.status = RunStatus.ERROR
            run.resume_state = None
            run.error_message = user_message
            # A failed run keeps the steps it finished (Deep Research: what it
            # searched and read; the browser: the actions and screenshots).
            if getattr(exc, "steps", None):
                run.steps = exc.steps
            if getattr(exc, "guardrail_events", None):
                run.guardrail_events = exc.guardrail_events
            if isinstance(exc, guardrails.GuardrailBlocked):
                await record_audit(db, run.user_id, "guardrail_blocked",
                                   details=f"agent={agent.id} run={run.id} {str(exc)[:150]}")
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)
            agent_stats_success = False
            await _release_credits(db, credit_txn, user, org, credit_cost, run.id)
            done_event = {"status": "error", "result": user_message}

        if suspended is not None:
            # Snapshot, approval request and status commit together, so a
            # decision can never reach a run whose state isn't saved yet.
            # Credits stay reserved; uploads stay until the run finishes.
            await db.commit()
            ap = suspended.approval
            await emit("status_change", {"status": RunStatus.WAITING_APPROVAL})
            await emit("approval_needed", {
                "approval_id": ap["id"],
                "step": ap["step"],
                "tool": ap["tool_name"],
                "input": ap["tool_input"],
                "timeout_seconds": ap["timeout_seconds"],
            })
            logger.info(
                "run_suspended run=%s approval=%s tool=%s", run.id, ap["id"], ap["tool_name"],
            )
            await _notify_approval_needed(
                db, user_id=run.user_id, agent_name=agent.name, run_id=run.id,
                approval_id=ap["id"], tool_name=ap["tool_name"],
                notification_id=approval_notification.id,
            )
            return

        await _finish_run(
            db, run, agent, user, redis_conn, emit,
            done_event=done_event, chat_message_id=chat_message_id,
            agent_stats_success=agent_stats_success, user_upload_paths=user_upload_paths,
        )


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
    store_memory: bool = True,
    chat_cost: Decimal | None = None,
) -> None:
    """Commit a run that has reached its end (its outcome is already set on
    *run*), tell its subscribers, then do what follows a finished run.

    The run and its chat message are saved in one transaction. Everything after
    `done` is best-effort and never changes the run's outcome.

    agent_stats_success: None leaves the agent's counters alone.
    store_memory: False for a run with nothing of its own to remember.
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

    if agent_stats_success is not None:
        await _record_agent_stats(agent.id, agent_stats_success)
    if store_memory and run.status == RunStatus.SUCCESS and run.result:
        await _queue_memory_store(run.id)

    # Clean up user-uploaded files (content already injected into prompt).
    # Tool-generated files must persist for user download.
    if user_upload_paths:
        await asyncio.to_thread(_cleanup_specific_files, user_upload_paths)

    # Record org activity (decoupled — never fails the run)
    if agent.org_id:
        try:
            event_map = {
                RunStatus.SUCCESS: "run.completed",
                RunStatus.ERROR: "run.failed",
                RunStatus.TIMEOUT: "run.timeout",
            }
            await record_activity(
                db, org_id=agent.org_id, actor_id=user.id,
                event_type=event_map.get(run.status, "run.completed"),
                target_type="run", target_id=run.id, target_name=agent.name,
                summary=f"run of {agent.name} {run.status}",
                metadata={"duration_ms": run.duration_ms, "model": run.model_used},
            )
            await db.commit()
        except Exception:
            logger.debug("activity_record_failed run=%s", run.id, exc_info=True)

    # Send notification (decoupled — never fails the run)
    await _send_run_notification(db, run, agent, user, redis_conn)

    # Send webhook callback (decoupled — never fails the run)
    await _send_webhook_callback(db, run, agent)

    # Trace to the platform collector / the owner's destinations (decoupled).
    await _queue_trace_export(db, run)


# ── Paused runs (resumable approvals) ─────────────────────────


async def _refund_run_reservation(db: AsyncSession, run: Run) -> None:
    """Release the credit reservation held by *run*, if any (idempotent)."""
    txn = (
        await db.execute(
            select(CreditTransaction).where(
                CreditTransaction.run_id == run.id,
                CreditTransaction.type == "reservation",
            )
        )
    ).scalar_one_or_none()
    if not txn:
        return  # BYOK run, or already confirmed / refunded
    user = (await db.execute(select(User).where(User.id == run.user_id))).scalar_one_or_none()
    if not user:
        return
    org = None
    if txn.org_id:
        org = (
            await db.execute(select(Organization).where(Organization.id == txn.org_id))
        ).scalar_one_or_none()
    await _release_credits(db, txn, user, org, abs(int(txn.amount)), run.id)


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


async def _claim_paused_run(db: AsyncSession, run: Run) -> str | None:
    """Take ownership of a paused run whose approval has been decided.

    Returns the decision (approved / rejected / expired), or None when there is
    nothing to resume: not paused (already resumed by a duplicate task, or
    finished), still awaiting a decision, or claimed concurrently.
    """
    state = run.resume_state
    if run.status != RunStatus.WAITING_APPROVAL or not state:
        logger.info("resume_skipped run=%s status=%s", run.id, run.status)
        return None

    approval_id = (state.get("pending") or {}).get("approval_id")
    approval = (
        await db.execute(select(ApprovalRequest).where(ApprovalRequest.id == approval_id))
    ).scalar_one_or_none() if approval_id else None
    if approval is None:
        # Nothing can ever decide this run.
        await _abort_paused_run(db, run, "RESUME_ERROR: approval request no longer exists")
        return None
    if approval.status == ApprovalStatus.PENDING:
        logger.info("resume_skipped run=%s reason=approval_pending", run.id)
        return None

    # Atomic WAITING → RUNNING transition: of two concurrent resume tasks only
    # one gets the row; the other is a no-op.
    claimed = await db.execute(
        update(Run)
        .where(Run.id == run.id, Run.status == RunStatus.WAITING_APPROVAL)
        .values(
            status=RunStatus.RUNNING,
            timeout_at=datetime.now(timezone.utc) + timedelta(seconds=TIMEOUT_SECONDS),
        )
        .returning(Run.id)
    )
    if claimed.fetchone() is None:
        await db.rollback()
        logger.info("resume_skipped run=%s reason=claimed_elsewhere", run.id)
        return None
    await db.commit()
    await db.refresh(run)
    return approval.status


async def _prepare_resumed_run(
    db: AsyncSession,
    run: Run,
    user: User,
    org: Organization | None,
    emit: Callable[[str, dict], Awaitable[None]],
) -> tuple[str, int, CreditTransaction | None, str | None, None] | None:
    """Restore model, BYOK key and the credit reservation of a resumed run.
    Returns None if the run was failed (with its reservation refunded)."""
    from app.core.llm_router import get_models, get_provider

    state = run.resume_state or {}
    model = state.get("model")
    await get_models(db)  # warm the catalog cache (provider + pricing)
    try:
        provider = get_provider(model)
    except ValueError:
        await _abort_paused_run(db, run, f"RESUME_ERROR: model {model} is no longer available")
        await emit("done", {"status": "error", "result": "RESUME_ERROR: model unavailable"})
        return None

    # The paused run keeps the billing mode it started with: a BYOK run needs
    # the key again; a platform run keeps its reserved credits even if the user
    # has added a key since.
    user_api_key: str | None = None
    if state.get("byok"):
        byok_key = (
            await db.execute(
                select(UserApiKey).where(
                    UserApiKey.user_id == user.id,
                    UserApiKey.provider == provider,
                    UserApiKey.is_active == True,  # noqa: E712
                ).limit(1)
            )
        ).scalar_one_or_none()
        try:
            user_api_key = await decrypt_api_key_async(byok_key.encrypted_key) if byok_key else None
        except Exception:
            logger.warning("byok_decrypt_failed user=%s run=%s", user.id, run.id, exc_info=True)
            user_api_key = None
        if not user_api_key:
            await _abort_paused_run(
                db, run, "BYOK_ERROR: Your API key for this provider was removed or can't be read.",
            )
            await emit("done", {"status": "error", "result": "BYOK_ERROR: API key unavailable"})
            return None
        byok_key.last_used_at = datetime.now(timezone.utc)
        credit_txn = None
        credit_cost = 0
    else:
        credit_txn = (
            await db.execute(
                select(CreditTransaction).where(
                    CreditTransaction.run_id == run.id,
                    CreditTransaction.type == "reservation",
                )
            )
        ).scalar_one_or_none()
        if credit_txn is None:
            # Platform-billed run without a live reservation — never run it
            # unpaid.
            await _abort_paused_run(db, run, "RESUME_ERROR: credit reservation not found")
            await emit("done", {"status": "error", "result": "RESUME_ERROR: credit reservation not found"})
            return None
        credit_cost = abs(int(credit_txn.amount))

    await db.commit()
    await emit("status_change", {"status": "running"})
    logger.info("run_resumed run=%s model=%s user=%s", run.id, model, user.id)
    return model, credit_cost, credit_txn, user_api_key, None


def _suspend_run(
    db: AsyncSession, run: Run, agent: Agent, exc: EngineSuspended, *, byok: bool,
) -> Notification:
    """Stage the pause: snapshot, partial progress and the approval request.
    The caller commits — all of it lands in one transaction."""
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
    ))
    notification = Notification(
        user_id=run.user_id,
        agent_id=agent.id,
        run_id=run.id,
        event="approval_needed",
        title=f"Approval needed: {ap['tool_name']}",
        body=f"Agent '{agent.name}' wants to call '{ap['tool_name']}'. Review and approve or reject.",
    )
    db.add(notification)
    return notification


async def _prepare_new_run(
    db: AsyncSession,
    run: Run,
    agent: Agent,
    user: User,
    org: Organization | None,
    effective_tier: str,
    emit: Callable[[str, dict], Awaitable[None]],
) -> tuple[str, int, CreditTransaction | None, str | None, UsageAlert | None] | None:
    """Select the model, resolve BYOK, enforce the monthly budget, reserve
    credits and mark the run RUNNING. Returns None if the run was failed."""
    # Load AI models from DB into cache
    from app.core.llm_router import select_model, get_credit_cost, get_provider, get_models
    db_models = await get_models(db)
    model = select_model(effective_tier, agent.model_preference, run.task, db_models=db_models)
    credit_cost = get_credit_cost(model, db_models=db_models)
    if run.mode == "research":
        # Enforced here — not only at the API — because research runs are also
        # created by the deep_research tool, workflow steps and evals.
        from app.core import research
        depth = (run.research or {}).get("depth") or "quick"
        allowed = research.allowed_depths(effective_tier)
        if depth not in allowed:
            await _fail(db, run, "RESEARCH_DEPTH_NOT_ALLOWED",
                        f"'{depth}' research isn't available on the {effective_tier} plan "
                        f"(available: {', '.join(allowed) or 'none'})")
            await emit("done", {"status": "error", "result": "RESEARCH_DEPTH_NOT_ALLOWED"})
            return None
        credit_cost = research.credit_cost(credit_cost, depth)
    provider = get_provider(model)

    # Check for BYOK (Bring Your Own Key) matching the model's provider
    user_api_key: str | None = None
    byok_key_row = await db.execute(
        select(UserApiKey).where(
            UserApiKey.user_id == user.id,
            UserApiKey.provider == provider,
            UserApiKey.is_active == True,  # noqa: E712
        ).limit(1)
    )
    byok_key = byok_key_row.scalar_one_or_none()
    if byok_key:
        try:
            user_api_key = await decrypt_api_key_async(byok_key.encrypted_key)
        except Exception:
            logger.warning("byok_decrypt_failed user=%s run=%s", user.id, run.id, exc_info=True)
            await _fail(db, run, "BYOK_ERROR", "Failed to decrypt your API key. Please re-add it.")
            await emit("done", {"status": "error", "result": "BYOK_ERROR: Failed to decrypt API key"})
            return
        byok_key.last_used_at = datetime.now(timezone.utc)

    # Monthly budget cap check (personal runs only, not BYOK, not org)
    usage_alert: UsageAlert | None = None
    if not user_api_key and not org:
        alert_result = await db.execute(
            select(UsageAlert).where(UsageAlert.user_id == user.id)
        )
        usage_alert = alert_result.scalar_one_or_none()
        if usage_alert and usage_alert.monthly_budget_enabled and usage_alert.monthly_budget_limit > 0:
            from app.api.v1.usage_alerts import _get_monthly_spending
            monthly = await _get_monthly_spending(db, user.id)
            if monthly + credit_cost > usage_alert.monthly_budget_limit:
                logger.warning("budget_exceeded user=%s monthly=%d limit=%d run=%s",
                               user.id, monthly, usage_alert.monthly_budget_limit, run.id)
                await _fail(db, run, "BUDGET_EXCEEDED",
                            f"Monthly budget limit of {usage_alert.monthly_budget_limit} credits exceeded "
                            f"({monthly} used). Adjust in Settings > Usage Alerts.")
                await emit("done", {"status": "error", "result": "BUDGET_EXCEEDED"})
                return

    # Credit reservation — reserve credits atomically before execution.
    # On success: confirm (keep deducted). On failure: release (refund).
    credit_txn: CreditTransaction | None = None
    if user_api_key:
        pass  # BYOK — no credit deduction needed
    elif org:
        # Org agent: reserve from org credit pool
        updated = await db.execute(
            update(Organization)
            .where(Organization.id == org.id, Organization.credits >= credit_cost)
            .values(credits=Organization.credits - credit_cost)
            .returning(Organization.credits)
        )
        row = updated.fetchone()
        if row is None:
            logger.warning("insufficient_credits user=%s org=%s needed=%d run=%s", user.id, org.id, credit_cost, run.id)
            await _fail(db, run, "INSUFFICIENT_CREDITS", f"Org needs {credit_cost} credits for {model}")
            await emit("done", {"status": "error", "result": "INSUFFICIENT_CREDITS"})
            return

        logger.info("credits_reserved user=%s org=%s amount=%d balance=%d run=%s", user.id, org.id, credit_cost, row[0], run.id)
        credit_txn = CreditTransaction(
            user_id=user.id,
            org_id=org.id,
            type="reservation",
            amount=-credit_cost,
            balance_after=row[0],
            description=f"Org agent run: {agent.name} ({model})",
            run_id=run.id,
            reference_id=run.id,
        )
        db.add(credit_txn)
    else:
        # Personal agent: reserve from user credits
        updated = await db.execute(
            update(User)
            .where(User.id == user.id, User.credits >= credit_cost)
            .values(credits=User.credits - credit_cost)
            .returning(User.credits)
        )
        row = updated.fetchone()
        if row is None:
            logger.warning("insufficient_credits user=%s needed=%d run=%s", user.id, credit_cost, run.id)
            await _fail(db, run, "INSUFFICIENT_CREDITS", f"Need {credit_cost} credits for {model}")
            await emit("done", {"status": "error", "result": "INSUFFICIENT_CREDITS"})
            return

        logger.info("credits_reserved user=%s amount=%d balance=%d run=%s", user.id, credit_cost, row[0], run.id)
        credit_txn = CreditTransaction(
            user_id=user.id,
            type="reservation",
            amount=-credit_cost,
            balance_after=row[0],
            description=f"Agent run: {agent.name} ({model})",
            run_id=run.id,
            reference_id=run.id,
        )
        db.add(credit_txn)

    # Mark run as running — commit credit reservation + status together
    run.status = RunStatus.RUNNING
    run.started_at = datetime.now(timezone.utc)
    run.timeout_at = datetime.now(timezone.utc) + timedelta(seconds=TIMEOUT_SECONDS)
    await db.commit()
    await emit("status_change", {"status": "running"})
    logger.info("run_started run=%s agent=%s model=%s user=%s", run.id, agent.id, model, user.id)
    return model, credit_cost, credit_txn, user_api_key, usage_alert


def _tool_credits(steps: list[dict] | None) -> int:
    """Credits tools charged during the run (image generation), for display
    in run.credits_used — already deducted by the tool, not deducted here."""
    return sum(
        int((call.get("image_generation") or {}).get("credits") or 0)
        for step in steps or [] for call in step.get("tool_calls") or []
    )


async def _release_credits(
    db: AsyncSession,
    credit_txn: CreditTransaction | None,
    user: User,
    org: Organization | None,
    credit_cost: int,
    run_id: str,
) -> None:
    """Release reserved credits back to the user/org on task failure."""
    if not credit_txn or credit_cost <= 0:
        return

    # Idempotency guard — prevent double-refund (fast in-memory path).
    if credit_txn.type == "refund":
        return

    # Atomically claim the reservation→refund transition. This guards the
    # cross-session race where the stuck-run reaper and the original worker both
    # try to finalize the same run: only the session whose UPDATE matches the
    # still-"reservation" row proceeds to move the balance; the loser is a no-op.
    claim = await db.execute(
        update(CreditTransaction)
        .where(CreditTransaction.id == credit_txn.id, CreditTransaction.type == "reservation")
        .values(type="refund")
        .returning(CreditTransaction.id)
    )
    if claim.fetchone() is None:
        # Already deducted or refunded by another session — nothing to release.
        return

    # Refund credits
    if org and credit_txn.org_id:
        result = await db.execute(
            update(Organization)
            .where(Organization.id == org.id)
            .values(credits=Organization.credits + credit_cost)
            .returning(Organization.credits)
        )
        new_balance = result.scalar_one()
        logger.info("credits_released user=%s org=%s amount=%d balance=%d run=%s", user.id, org.id, credit_cost, new_balance, run_id)
    else:
        result = await db.execute(
            update(User)
            .where(User.id == user.id)
            .values(credits=User.credits + credit_cost)
            .returning(User.credits)
        )
        new_balance = result.scalar_one()
        logger.info("credits_released user=%s amount=%d balance=%d run=%s", user.id, credit_cost, new_balance, run_id)

    # Update the reservation transaction to a refund
    credit_txn.type = "refund"
    credit_txn.description = f"Refund (task failed): {credit_txn.description}"
    credit_txn.balance_after = new_balance


async def _update_agent_stats(db: AsyncSession, agent_id: str, success: bool) -> None:
    """Atomically update total_runs and success_rate using SQL expressions."""
    success_increment = 1 if success else 0
    await db.execute(
        update(Agent)
        .where(Agent.id == agent_id)
        .values(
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
        async with _get_session_factory()() as stats_db:
            await _update_agent_stats(stats_db, agent_id, success)
            await stats_db.commit()
    except Exception:
        logger.warning("agent_stats_update_failed agent=%s", agent_id, exc_info=True)


async def _bump_prompt_template_use(template_id: str | None) -> None:
    """Fire-and-forget counter bump on prompt_templates.use_count.

    Runs in its own session so failures here never roll back the run-level
    commit that just finished. Counter drift under heavy concurrency is
    acceptable — this is for marketplace ranking, not billing.
    """
    if not template_id:
        return
    try:
        from app.core.database import AsyncSessionFactory
        from app.models.prompt_template import PromptTemplate
        async with AsyncSessionFactory() as bg_db:
            await bg_db.execute(
                update(PromptTemplate)
                .where(PromptTemplate.id == template_id)
                .values(use_count=PromptTemplate.use_count + 1)
            )
            await bg_db.commit()
    except Exception:
        logger.debug("prompt_use_count_bump_failed template=%s", template_id, exc_info=True)


async def _fail(db: AsyncSession, run: Run, code: str, message: str) -> None:
    run.status = RunStatus.ERROR
    run.error_message = f"{code}: {message}"
    run.completed_at = datetime.now(timezone.utc)
    await db.commit()


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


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


# ── Usage alerts ──────────────────────────────────────────────

_ALERT_COOLDOWN = timedelta(hours=24)


async def _check_usage_alerts(
    db: AsyncSession, user: User, alert: UsageAlert | None = None
) -> None:
    """Check if user's credit balance or monthly spending triggers an alert."""
    if alert is None:
        result = await db.execute(
            select(UsageAlert).where(UsageAlert.user_id == user.id)
        )
        alert = result.scalar_one_or_none()
    if not alert:
        return

    now = datetime.now(timezone.utc)

    # Low credit alert
    if (
        alert.low_credit_enabled
        and user.credits <= alert.low_credit_threshold
        and (not alert.last_low_credit_alert_at or now - alert.last_low_credit_alert_at >= _ALERT_COOLDOWN)
    ):
        await _send_usage_notification(
            db, user, alert,
            title=f"Low credit balance: {user.credits} credits remaining",
            body=f"Your credit balance has dropped to {user.credits}. "
                 f"Your alert threshold is set to {alert.low_credit_threshold} credits.",
            event="low_credits",
        )
        alert.last_low_credit_alert_at = now

    # Monthly budget alert (warn at 80% and 100%)
    if alert.monthly_budget_enabled and alert.monthly_budget_limit > 0:
        from app.api.v1.usage_alerts import _get_monthly_spending
        monthly = await _get_monthly_spending(db, user.id)
        threshold_80 = int(alert.monthly_budget_limit * 0.8)

        if (
            monthly >= alert.monthly_budget_limit
            and (not alert.last_budget_alert_at or now - alert.last_budget_alert_at >= _ALERT_COOLDOWN)
        ):
            await _send_usage_notification(
                db, user, alert,
                title=f"Monthly budget reached: {monthly}/{alert.monthly_budget_limit} credits",
                body=f"You have spent {monthly} credits this month, reaching your "
                     f"budget limit of {alert.monthly_budget_limit}. New runs will be blocked.",
                event="budget_exceeded",
            )
            alert.last_budget_alert_at = now
        elif (
            monthly >= threshold_80
            and (not alert.last_budget_alert_at or now - alert.last_budget_alert_at >= _ALERT_COOLDOWN)
        ):
            await _send_usage_notification(
                db, user, alert,
                title=f"Monthly budget warning: {monthly}/{alert.monthly_budget_limit} credits (80%)",
                body=f"You have used {monthly} of your {alert.monthly_budget_limit} credit budget this month.",
                event="budget_warning",
            )
            alert.last_budget_alert_at = now

    await db.commit()


async def _send_usage_notification(
    db: AsyncSession, user: User, alert: UsageAlert, *, title: str, body: str, event: str
) -> None:
    """Create in-app and/or email notification for usage alerts."""
    if alert.alert_in_app:
        db.add(Notification(
            user_id=user.id,
            event=event,
            title=title,
            body=body,
        ))

    if alert.alert_email and user.email and user.email_notifications:
        try:
            html = (
                f"<h2>{html_escape(title)}</h2>"
                f"<p>{html_escape(body)}</p>"
                f"<p><a href=\"{html_escape(settings.FRONTEND_URL)}/settings/usage-alerts\">Manage alert settings</a></p>"
            )
            await send_email(user.email, title, html)
        except Exception:
            logger.debug("usage_alert_email_failed user=%s event=%s", user.id, event, exc_info=True)

    logger.info("usage_alert_sent user=%s event=%s", user.id, event)


# ── Run notifications ─────────────────────────────────────────


_EVENT_MAP = {RunStatus.SUCCESS: "on_success", RunStatus.ERROR: "on_failure", RunStatus.TIMEOUT: "on_timeout"}

_TITLE_MAP = {
    RunStatus.SUCCESS: "Run completed successfully",
    RunStatus.ERROR: "Run failed",
    RunStatus.TIMEOUT: "Run timed out",
}


async def _send_run_notification(
    db: AsyncSession, run: Run, agent: Agent, user: User,
    redis_conn: aioredis.Redis | None = None,
) -> None:
    """Create in-app notification and optionally send email after a run completes."""
    try:
        event_field = _EVENT_MAP.get(run.status)
        if not event_field:
            return

        result = await db.execute(
            select(NotificationSetting).where(
                NotificationSetting.agent_id == agent.id,
                NotificationSetting.user_id == user.id,
            )
        )
        setting = result.scalar_one_or_none()

        # No settings row = default (all events, in-app only)
        if setting and not getattr(setting, event_field):
            return

        title = f"{agent.name}: {_TITLE_MAP[run.status]}"
        body = run.task[:200]

        # In-app notification
        if not setting or setting.channel_in_app:
            notif = Notification(
                user_id=user.id,
                agent_id=agent.id,
                run_id=run.id,
                event=run.status,
                title=title,
                body=body,
            )
            db.add(notif)
            await db.commit()  # python-side default makes notif.id available without a refresh

            # Push to the user's real-time stream so the bell updates instantly
            # instead of waiting for the 30s poll. Best-effort — a pub/sub failure
            # must not break the run or block email below. created_at is stamped
            # client-side (the stream only triggers a refetch, never reads it).
            if redis_conn is not None:
                try:
                    await _publish(redis_conn, f"user:{user.id}", "notification", {
                        "id": notif.id,
                        "title": notif.title,
                        "body": notif.body,
                        "event": notif.event,
                        "run_id": notif.run_id,
                        # A step of a multi-step agent's run (or of a workflow run):
                        # listed in the bell, not popped up.
                        "workflow_run_id": run.workflow_run_id,
                        "pipeline_step": run.pipeline_step,
                        "agent_id": notif.agent_id,
                        "is_read": False,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    })
                except Exception:
                    logger.warning("notification_publish_failed run=%s", run.id, exc_info=True)

            # Prune old notifications — keep max 200 per user (ID-based to avoid
            # off-by-one when multiple notifications share the same timestamp)
            _MAX_NOTIFICATIONS = 200
            excess_ids = (
                select(Notification.id)
                .where(Notification.user_id == user.id)
                .order_by(Notification.created_at.desc(), Notification.id.desc())
                .offset(_MAX_NOTIFICATIONS)
            )
            await db.execute(
                delete(Notification).where(Notification.id.in_(excess_ids))
            )
            await db.commit()

        # Email notification (check global toggle + per-agent setting)
        if setting and setting.channel_email and user.email and user.email_notifications:

            html = (
                f"<h2>{html_escape(title)}</h2>"
                f"<p><strong>Task:</strong> {html_escape(body)}</p>"
                f"<p><strong>Status:</strong> {html_escape(run.status)}</p>"
                f"<p><a href=\"{settings.FRONTEND_URL}/runs/{run.id}\">View run details</a></p>"
            )
            await send_email(user.email, title, html)

        # Web Push notification (per-agent opt-in; no-op unless VAPID configured
        # and the user has registered at least one browser subscription)
        if setting and setting.channel_push:
            await _send_web_push(db, user.id, title, body, run.id)

    except Exception:
        logger.exception("Failed to send notification for run %s", run.id)


async def _send_web_push(
    db: AsyncSession, user_id: str, title: str, body: str, run_id: str,
    *,
    url: str | None = None,
    tag: str | None = None,
    require_interaction: bool = False,
) -> None:
    """Deliver a Web Push message to all of a user's registered browsers.

    url: page opened when the notification is tapped (default: the run).
    tag: notifications with the same tag replace each other (default: run id).
    require_interaction: keep the notification on screen until the user acts
        (used for approvals, which block the run).

    No-op when VAPID isn't configured or the user has no subscriptions. Dead
    subscriptions (HTTP 404/410 from the push service) are pruned. Never raises
    into the caller — a push failure must not affect the run.
    """
    if not (settings.VAPID_PRIVATE_KEY and settings.VAPID_PUBLIC_KEY):
        return

    from app.models.push_subscription import PushSubscription

    subs = (await db.execute(
        select(PushSubscription).where(PushSubscription.user_id == user_id)
    )).scalars().all()
    if not subs:
        return

    # Keep the payload well under the ~4KB Web Push limit.
    payload = json.dumps({
        "title": title[:200],
        "body": body[:300],
        "run_id": run_id,
        "url": url or f"/runs/{run_id}",
        "tag": tag or run_id,
        "require_interaction": require_interaction,
    })

    from pywebpush import webpush, WebPushException

    vapid_claims = {"sub": settings.VAPID_SUBJECT}
    dead_ids: list[str] = []

    for sub in subs:
        try:
            await asyncio.to_thread(
                webpush,
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims=dict(vapid_claims),  # pywebpush mutates (adds exp/aud)
                timeout=10,
            )
        except WebPushException as e:
            status_code = getattr(e.response, "status_code", None)
            if status_code in (404, 410):
                dead_ids.append(sub.id)  # subscription expired/unsubscribed
            else:
                logger.warning("web_push_failed user=%s status=%s", user_id, status_code)
        except Exception:
            logger.warning("web_push_error user=%s sub=%s", user_id, sub.id, exc_info=True)

    if dead_ids:
        await db.execute(
            delete(PushSubscription).where(PushSubscription.id.in_(dead_ids))
        )
        await db.commit()


async def _notify_approval_needed(
    db: AsyncSession,
    *,
    user_id: str,
    agent_name: str,
    run_id: str,
    approval_id: str,
    tool_name: str,
    notification_id: str | None,
    title: str | None = None,
    body: str | None = None,
) -> None:
    """Real-time bell update + Web Push for a new approval request.

    The in-app Notification row is created by the caller in its own
    transaction. Push goes to every browser the user registered, regardless of
    per-agent push settings (those cover run-finished events): an approval
    blocks the run until this user acts. Best-effort — never raises.
    """
    # (title / body given: the request isn't a tool call — an approval step.)
    title = title or f"Approval needed: {tool_name}"
    body = body or f"Agent '{agent_name}' wants to call '{tool_name}'. Review and approve or reject."
    try:
        if notification_id:
            conn = await _get_redis()
            await _publish(conn, f"user:{user_id}", "notification", {
                "id": notification_id,
                "title": title,
                "body": body,
                "event": "approval_needed",
                "run_id": run_id,
                "is_read": False,
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
    except Exception:
        logger.warning("approval_notification_publish_failed run=%s", run_id, exc_info=True)
    try:
        await _send_web_push(
            db, user_id, title, body, run_id,
            url=f"/approvals/{approval_id}",
            tag=f"approval-{approval_id}",
            require_interaction=True,
        )
    except Exception:
        logger.warning("approval_push_failed run=%s", run_id, exc_info=True)


# ── Webhook callbacks ─────────────────────────────────────────


async def _send_webhook_callback(
    db: AsyncSession, run: Run, agent: Agent
) -> None:
    """POST run result to configured webhook callback URL."""
    try:
        result = await db.execute(
            select(AgentWebhook).where(
                AgentWebhook.agent_id == agent.id,
                AgentWebhook.is_active == True,  # noqa: E712
            )
        )
        webhook = result.scalar_one_or_none()
        if not webhook or not webhook.callback_url:
            return

        if run.status not in (webhook.events or []):
            return

        import hashlib
        import hmac
        import httpx
        from app.tools._ssrf import check_ssrf
        from app.models.webhook_delivery import WebhookDelivery

        # SSRF check — resolve DNS and pin IP to prevent DNS rebinding
        from urllib.parse import urlparse
        resolved_ip = await check_ssrf(webhook.callback_url)
        parsed = urlparse(webhook.callback_url)
        safe_url = parsed._replace(
            netloc=f"{resolved_ip}:{parsed.port}" if parsed.port else resolved_ip,
        ).geturl()

        payload = {
            "event": f"run.{run.status}",
            "agent_id": agent.id,
            "agent_name": agent.name,
            "run_id": run.id,
            "task": run.task[:200],
            "status": run.status,
            "duration_ms": run.duration_ms,
            "timestamp": run.completed_at.isoformat() if run.completed_at else None,
        }
        # Structured output: the typed answer, for automations.
        if run.output is not None:
            payload["output"] = run.output
        # A multi-step agent's run: how far it got and what its steps cost.
        if run.pipeline:
            payload["steps"] = {k: run.pipeline.get(k) for k in ("current_step", "total_steps", "credits", "cost")}

        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Host": parsed.hostname or "",
        }
        if webhook.callback_secret:
            secret = await decrypt_api_key_async(webhook.callback_secret)
            signature = hmac.HMAC(
                secret.encode(),
                json.dumps(payload, sort_keys=True).encode(),
                hashlib.sha256,
            ).hexdigest()
            headers["X-Webhook-Signature"] = signature

        import time as time_mod
        start_time = time_mod.monotonic()
        error_msg = None
        status_code = None
        success = False

        try:
            async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
                resp = await client.post(safe_url, json=payload, headers=headers)
            status_code = resp.status_code
            success = 200 <= resp.status_code < 300
        except Exception as e:
            error_msg = str(e)[:500]

        elapsed_ms = int((time_mod.monotonic() - start_time) * 1000)

        # Record delivery attempt
        delivery = WebhookDelivery(
            webhook_id=webhook.id,
            run_id=run.id,
            event=f"run.{run.status}",
            url=webhook.callback_url[:2048],
            status_code=status_code,
            success=success,
            error_message=error_msg,
            duration_ms=elapsed_ms,
        )
        db.add(delivery)

        if success:
            logger.info("webhook_sent run=%s url=%s status=%d", run.id, webhook.callback_url[:100], status_code)
        else:
            logger.warning("webhook_failed run=%s url=%s status=%s error=%s", run.id, webhook.callback_url[:100], status_code, error_msg)

        webhook.last_callback_at = datetime.now(timezone.utc)
        await db.commit()

    except Exception:
        logger.exception("webhook_failed run=%s agent=%s", run.id, agent.id)


# ── Workflow orchestrator ─────────────────────────────────────


async def _queue_memory_store(run_id: str) -> None:
    try:
        # .delay() is blocking broker I/O — never on the shared event loop.
        await asyncio.to_thread(store_run_memory_task.delay, run_id)
    except Exception:  # memory is best-effort; a broker hiccup must not fail the run
        logger.warning("memory_store_queue_failed run=%s", run_id, exc_info=True)


@celery_app.task(
    name="store_run_memory",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    soft_time_limit=300,
    time_limit=330,
)
def store_run_memory_task(run_id: str) -> None:
    """A finished run's long-term memory (row + vector). Idempotent."""
    run_async(_store_run_memory(run_id))


async def _store_run_memory(run_id: str) -> None:
    from app.models.agent_memory import AgentMemory
    async with _get_session_factory()() as db:
        run = await db.get(Run, run_id)
        if run is None or run.status != RunStatus.SUCCESS or not run.result:
            return
        exists = (await db.execute(select(AgentMemory.id).where(AgentMemory.run_id == run_id).limit(1))).scalar_one_or_none()
        if exists:
            return
        await memory.store(db, run.agent_id, run.id, run.task, run.result)
        await db.commit()


async def _queue_trace_export(db: AsyncSession, run: Run) -> None:
    try:
        from app.workers.trace_export import user_has_destinations
        if get_settings().OTEL_EXPORTER_OTLP_ENDPOINT or await user_has_destinations(db, run.user_id):
            await asyncio.to_thread(export_run_trace_task.delay, run.id)
    except Exception:
        logger.debug("trace_export_queue_failed run=%s", run.id, exc_info=True)


@celery_app.task(name="export_run_trace", soft_time_limit=120, time_limit=150)
def export_run_trace_task(run_id: str) -> None:
    """Send a finished run's trace (core/tracing.py). Failures are recorded on
    each destination, never retried in a loop."""
    async def _go() -> None:
        from app.workers.trace_export import export_run
        async with _get_session_factory()() as db:
            await export_run(db, run_id)
    run_async(_go())


@celery_app.task(
    name="run_workflow",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    # A workflow runs its steps' child runs sequentially inline, so a multi-step
    # workflow needs more than the default 600s/660s. Idempotency guard prevents
    # re-execution of a terminal run on retry.
    soft_time_limit=2400,
    time_limit=2700,
)
def run_workflow_task(self, workflow_run_id: str) -> None:
    from app.core.metrics import task_duration_seconds
    from concurrent.futures import CancelledError
    with task_duration_seconds.labels("run_workflow").time():
        try:
            run_async(_execute_workflow(workflow_run_id))
        except CancelledError:
            # The executor stopped itself: another one holds the run's lease
            # (workflow_runner._keep_lease). That one finishes the run.
            logger.warning("workflow_executor_stopped workflow_run=%s", workflow_run_id)


def _resolve_template(template: str, user_input: str, step_results: dict[int, str]) -> str:
    """Replace {{input}} and {{step_N.result}} placeholders in task template.

    Step references are resolved first so user input cannot inject {{step_N.result}}.
    """
    import re
    # Use a callback to replace all placeholders in a single pass,
    # preventing step results from injecting {{input}} or other placeholders.
    def _replacer(m: re.Match) -> str:
        full = m.group(0)
        if full == "{{input}}":
            return user_input
        step_match = re.match(r"\{\{step_(\d+)\.result\}\}", full)
        if step_match:
            return step_results.get(int(step_match.group(1)), "")
        return full

    return re.sub(r"\{\{(?:input|step_\d+\.result)\}\}", _replacer, template)


def _evaluate_condition(source: str, operator: str, value: str) -> bool:
    """Evaluate a condition expression for workflow branching."""
    import re

    if operator == "contains":
        return value.lower() in source.lower()
    if operator == "not_contains":
        return value.lower() not in source.lower()
    if operator == "equals":
        return source.strip().lower() == value.strip().lower()
    if operator == "not_equals":
        return source.strip().lower() != value.strip().lower()
    if operator == "regex_match":
        try:
            # Limit pattern length to prevent ReDoS
            if len(value) > 500:
                return False
            return bool(re.search(value, source[:10000]))
        except re.error:
            return False
    if operator == "is_empty":
        return not source.strip()
    if operator == "is_not_empty":
        return bool(source.strip())
    return False


async def _execute_workflow(workflow_run_id: str) -> None:
    from app.models.workflow_run import WorkflowRun

    redis_conn = await _get_redis()
    async with _get_session_factory()() as db:
        engine = (
            await db.execute(select(WorkflowRun.engine).where(WorkflowRun.id == workflow_run_id))
        ).scalar_one_or_none()
    try:
        if engine == "langgraph":
            from app.workers import workflow_runner
            await workflow_runner.execute(workflow_run_id, redis_conn)
        else:
            await _execute_workflow_inner(workflow_run_id, redis_conn)
    finally:
        await _queue_workflow_trace(workflow_run_id)


async def _queue_workflow_trace(workflow_run_id: str) -> None:
    """Once a workflow run has ended, send the root span of its trace (its
    steps' runs were exported as they finished). Best-effort."""
    from app.models.workflow_run import WorkflowRun
    from app.workers.trace_export import user_has_destinations

    try:
        async with _get_session_factory()() as db:
            row = (await db.execute(
                select(WorkflowRun.status, WorkflowRun.user_id).where(WorkflowRun.id == workflow_run_id)
            )).one_or_none()
            if row is None or row.status not in RunStatus.TERMINAL:
                return
            if get_settings().OTEL_EXPORTER_OTLP_ENDPOINT or await user_has_destinations(db, row.user_id):
                await asyncio.to_thread(export_workflow_trace_task.delay, workflow_run_id)
    except Exception:
        logger.debug("workflow_trace_export_queue_failed workflow_run=%s", workflow_run_id, exc_info=True)


@celery_app.task(name="export_workflow_trace", soft_time_limit=120, time_limit=150)
def export_workflow_trace_task(workflow_run_id: str) -> None:
    async def _go() -> None:
        from app.workers.trace_export import export_workflow_run
        async with _get_session_factory()() as db:
            await export_workflow_run(db, workflow_run_id)
    run_async(_go())


@celery_app.task(
    name="resume_stale_workflow_runs",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def resume_stale_workflow_runs_task() -> None:
    """Re-enqueue checkpointed workflow runs left without a worker."""
    async def _go() -> None:
        from app.models.workflow_run import WorkflowRun
        redis_conn = await _get_redis()
        if not await redis_conn.set("lock:resume_stale_workflow_runs", "1", nx=True, ex=55):
            return
        # Checked here so a deployment that doesn't use the engine never loads it.
        async with _get_session_factory()() as db:
            unfinished = (await db.execute(
                select(WorkflowRun.id)
                .where(WorkflowRun.engine == "langgraph", WorkflowRun.status.in_(RunStatus.IN_PROGRESS)).limit(1)
            )).first()
        if unfinished is None:
            return
        from app.workers import workflow_runner
        await workflow_runner.resume_stale(redis_conn)
    run_async(_go())


@celery_app.task(
    name="resume_stale_pipeline_runs",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def resume_stale_pipeline_runs_task() -> None:
    """Re-enqueue runs of multi-step agents left without a worker."""
    async def _go() -> None:
        redis_conn = await _get_redis()
        if not await redis_conn.set("lock:resume_stale_pipeline_runs", "1", nx=True, ex=55):
            return
        # Checked here so a deployment without multi-step agents never loads the engine.
        async with _get_session_factory()() as db:
            any_pipeline = (await db.execute(
                select(Agent.id).where(Agent.pipeline.is_not(None)).limit(1))).first()
        if any_pipeline is None:
            return
        from app.workers import pipeline_runner
        await pipeline_runner.resume_stale(redis_conn)
    run_async(_go())


@celery_app.task(name="prune_workflow_checkpoints", soft_time_limit=300, time_limit=360)
def prune_workflow_checkpoints_task() -> None:
    """Delete the saved graph state of workflow runs that ended a while ago."""
    async def _go() -> None:
        # No checkpoint tables → the engine was never used: nothing to prune,
        # and opening the checkpointer would create them.
        async with _get_session_factory()() as db:
            if (await db.execute(text("SELECT to_regclass('checkpoints')"))).scalar() is None:
                return
        from app.workers import workflow_runner
        pruned = await workflow_runner.prune_checkpoints()
        if pruned:
            logger.info("workflow_checkpoints_pruned threads=%d", pruned)
    run_async(_go())


async def _execute_workflow_inner(workflow_run_id: str, redis_conn: aioredis.Redis) -> None:
    """Execute a workflow run from start to finish.

    Wrapped in a top-level try/except so an uncaught exception always leaves
    the WorkflowRun in a TERMINAL state and notifies WS subscribers — without
    this, a worker crash leaves the run RUNNING forever and credits already
    deducted from child runs are silently lost from the user's view.
    See PRODUCTION_AUDIT CRIT-REL-1.
    """
    from app.models.workflow import Workflow
    from app.models.workflow_run import WorkflowRun

    channel = f"workflow_run:{workflow_run_id}"

    try:
        await _execute_workflow_body(workflow_run_id, redis_conn, channel)
    except Exception:
        logger.exception("workflow_uncaught_error workflow_run=%s", workflow_run_id)
        # Best-effort: mark TERMINAL and emit done. New session to bypass any
        # broken outer transaction state.
        try:
            async with _get_session_factory()() as cleanup_db:
                wf_row = await cleanup_db.execute(
                    select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
                )
                wf_run = wf_row.scalar_one_or_none()
                if wf_run and wf_run.status not in RunStatus.TERMINAL:
                    wf_run.status = RunStatus.ERROR
                    wf_run.error_message = "Workflow worker crashed; see server logs"
                    wf_run.completed_at = datetime.now(timezone.utc)
                    await cleanup_db.commit()
            await _publish(redis_conn, channel, "done", {
                "status": "error",
                "result": "Workflow worker crashed; see server logs",
            })
        except Exception:
            logger.exception("workflow_cleanup_failed workflow_run=%s", workflow_run_id)
        raise


async def _execute_workflow_body(
    workflow_run_id: str, redis_conn: aioredis.Redis, channel: str,
) -> None:
    from app.models.workflow import Workflow
    from app.models.workflow_run import WorkflowRun

    async with _get_session_factory()() as db:
        result = await db.execute(select(WorkflowRun).where(WorkflowRun.id == workflow_run_id))
        wf_run = result.scalar_one_or_none()
        if not wf_run:
            return

        # Idempotency: skip re-execution on Celery retry (see CRIT-REL-2)
        if wf_run.status in RunStatus.TERMINAL:
            logger.info("workflow_execute_skipped workflow_run=%s status=%s", workflow_run_id, wf_run.status)
            payload = {"status": str(wf_run.status), "result": wf_run.error_message or ""}
            await _publish(redis_conn, channel, "done", payload)
            return

        wf_result = await db.execute(select(Workflow).where(Workflow.id == wf_run.workflow_id))
        workflow = wf_result.scalar_one_or_none()
        if not workflow:
            wf_run.status = RunStatus.ERROR
            wf_run.error_message = "Workflow definition not found"
            wf_run.completed_at = datetime.now(timezone.utc)
            await db.commit()
            await _publish(redis_conn, channel, "done", {"status": "error", "result": "Workflow not found"})
            return

        wf_run.status = RunStatus.RUNNING
        wf_run.started_at = datetime.now(timezone.utc)
        await db.commit()
        await _publish(redis_conn, channel, "status_change", {"status": "running"})

        steps = workflow.steps
        step_results: dict[int, str] = {}
        start_ms = _now_ms()
        total_credits = 0
        total_cost = 0.0

        # Build lookup: step_number → index for O(1) branching
        step_lookup = {s["step_number"]: i for i, s in enumerate(steps)}
        pointer = 0
        executions = 0
        MAX_EXECUTIONS = 50
        # Stop before the Celery hard limit (2700s) so a long workflow finalizes
        # gracefully instead of being force-killed and left stuck RUNNING.
        _WORKFLOW_WALL_BUDGET_MS = 2_100_000  # 35 min
        last_executed_step_num = steps[0]["step_number"] if steps else 0

        while pointer < len(steps) and executions < MAX_EXECUTIONS:
            if _now_ms() - start_ms > _WORKFLOW_WALL_BUDGET_MS:
                wf_run.status = RunStatus.TIMEOUT
                wf_run.error_message = "Workflow exceeded its time budget"
                wf_run.total_credits_used = total_credits
                wf_run.total_cost = total_cost
                wf_run.duration_ms = _now_ms() - start_ms
                wf_run.completed_at = datetime.now(timezone.utc)
                await db.commit()
                await _publish(redis_conn, channel, "done", {"status": "timeout", "result": wf_run.error_message})
                return

            step_def = steps[pointer]
            step_num = step_def["step_number"]
            step_type = step_def.get("step_type", "agent")
            executions += 1

            wf_run.current_step = step_num
            await db.commit()

            if step_type == "approval":
                # Only the checkpointed engine can pause (the API refuses to
                # start such a workflow on this one).
                raise RuntimeError("approval steps need WORKFLOW_ENGINE=langgraph")

            # ── Condition step: evaluate and branch ──
            if step_type == "condition":
                cond = step_def["condition"]
                source_resolved = _resolve_template(cond["source"], wf_run.input, step_results)
                matched = _evaluate_condition(source_resolved, cond["operator"], cond.get("value", ""))
                next_step_num = cond["then_step"] if matched else cond["else_step"]

                await _publish(redis_conn, channel, "step_done", {
                    "step": step_num,
                    "status": "condition",
                    "result": f"Condition {'matched' if matched else 'not matched'} → Step {next_step_num}",
                })

                pointer = step_lookup[next_step_num]
                continue

            # ── Parallel step: run branches concurrently ──
            if step_type == "parallel":
                branches = step_def.get("branches") or []
                on_error = step_def.get("on_error", "stop")

                await _publish(redis_conn, channel, "step_start", {
                    "step": step_num,
                    "parallel": True,
                    "branches": len(branches),
                })

                # Create one child run per branch (Run.id is assigned at
                # construction, so a single commit suffices).
                children: list[Run] = []
                for b in branches:
                    resolved = _resolve_template(b["task_template"], wf_run.input, step_results)
                    child = Run(
                        agent_id=b["agent_id"],
                        user_id=wf_run.user_id,
                        task=resolved,
                        status=RunStatus.PENDING,
                        workflow_run_id=wf_run.id,
                        workflow_step=step_num,
                    )
                    db.add(child)
                    children.append(child)
                await db.commit()
                child_ids = [c.id for c in children]

                # Execute all branches concurrently — LLM calls are I/O-bound, so
                # this is real parallelism and keeps wall-clock ≈ a single branch.
                # Each _execute_inner opens its own session + handles its own credit
                # reservation; concurrent per-user deductions serialise on the row.
                await asyncio.gather(
                    *[_execute_inner(cid, redis_conn) for cid in child_ids],
                    return_exceptions=True,
                )

                branch_results: list[str] = []
                any_failed = False
                for idx, cid in enumerate(child_ids):
                    # Column query (not the entity) so we read each child's freshly
                    # committed outcome, bypassing this session's identity map — the
                    # child objects were created here as PENDING and would read stale.
                    row = (
                        await db.execute(
                            select(
                                Run.status, Run.result, Run.credits_used,
                                Run.total_cost, Run.error_message,
                            ).where(Run.id == cid)
                        )
                    ).first()
                    if row is None:
                        any_failed = True
                        branch_results.append(f"[Branch {idx + 1}] (run missing)")
                        continue
                    total_credits += row.credits_used or 0
                    total_cost += float(row.total_cost or 0)
                    if row.status == RunStatus.SUCCESS:
                        branch_results.append(f"[Branch {idx + 1}] {row.result or ''}")
                    else:
                        any_failed = True
                        branch_results.append(
                            f"[Branch {idx + 1}] (failed: {row.error_message or row.status})"
                        )

                step_results[step_num] = "\n\n".join(branch_results)
                last_executed_step_num = step_num

                await _publish(redis_conn, channel, "step_done", {
                    "step": step_num,
                    "status": "error" if any_failed else "success",
                    "result": step_results[step_num][:500],
                })

                if any_failed and on_error == "stop":
                    wf_run.status = RunStatus.ERROR
                    wf_run.error_message = f"Step {step_num} (parallel) had a failed branch"
                    wf_run.total_credits_used = total_credits
                    wf_run.total_cost = total_cost
                    wf_run.duration_ms = _now_ms() - start_ms
                    wf_run.completed_at = datetime.now(timezone.utc)
                    await db.commit()
                    await _publish(redis_conn, channel, "done", {
                        "status": "error",
                        "result": wf_run.error_message,
                    })
                    return

                pointer += 1
                continue

            # ── Agent step: execute agent ──
            agent_id = step_def["agent_id"]
            task_template = step_def["task_template"]
            on_error = step_def.get("on_error", "stop")

            resolved_task = _resolve_template(task_template, wf_run.input, step_results)

            await _publish(redis_conn, channel, "step_start", {
                "step": step_num,
                "agent_id": agent_id,
                "task": resolved_task[:200],
            })

            # A research step: the plan's allowed depths are enforced when
            # the run starts (_prepare_new_run), like every research run.
            step_research = step_def.get("research")
            child_run = Run(
                agent_id=agent_id,
                user_id=wf_run.user_id,
                task=resolved_task,
                status=RunStatus.PENDING,
                workflow_run_id=wf_run.id,
                workflow_step=step_num,
                mode="research" if step_research else "standard",
                research={"depth": step_research.get("depth", "quick"), "include_kb": True} if step_research else None,
            )
            db.add(child_run)
            await db.commit()
            await db.refresh(child_run)

            # Execute child run inline (reuses existing _execute_inner)
            await _execute_inner(child_run.id, redis_conn)

            # Reload to get results
            await db.refresh(child_run)

            await _publish(redis_conn, channel, "step_done", {
                "step": step_num,
                "status": child_run.status,
                "result": (child_run.result or child_run.error_message or "")[:500],
            })

            total_credits += child_run.credits_used or 0
            total_cost += float(child_run.total_cost or 0)
            last_executed_step_num = step_num

            if child_run.status == RunStatus.SUCCESS:
                step_results[step_num] = child_run.result or ""
            else:
                if on_error == "stop":
                    wf_run.status = RunStatus.ERROR
                    wf_run.error_message = f"Step {step_num} failed: {child_run.error_message or child_run.status}"
                    wf_run.total_credits_used = total_credits
                    wf_run.total_cost = total_cost
                    wf_run.duration_ms = _now_ms() - start_ms
                    wf_run.completed_at = datetime.now(timezone.utc)
                    await db.commit()
                    await _publish(redis_conn, channel, "done", {
                        "status": "error",
                        "result": wf_run.error_message,
                    })
                    return
                step_results[step_num] = ""

            pointer += 1

        # Guard: exceeded max executions (likely infinite loop)
        if executions >= MAX_EXECUTIONS and pointer < len(steps):
            wf_run.status = RunStatus.ERROR
            wf_run.error_message = f"Workflow exceeded maximum of {MAX_EXECUTIONS} step executions (possible infinite loop)"
            wf_run.total_credits_used = total_credits
            wf_run.total_cost = total_cost
            wf_run.duration_ms = _now_ms() - start_ms
            wf_run.completed_at = datetime.now(timezone.utc)
            await db.commit()
            await _publish(redis_conn, channel, "done", {
                "status": "error",
                "result": wf_run.error_message,
            })
            return

        # All steps completed
        last_result = step_results.get(last_executed_step_num, "")
        wf_run.status = RunStatus.SUCCESS
        wf_run.result = last_result
        wf_run.total_credits_used = total_credits
        wf_run.total_cost = total_cost
        wf_run.duration_ms = _now_ms() - start_ms
        wf_run.completed_at = datetime.now(timezone.utc)
        await db.commit()

        await _publish(redis_conn, channel, "done", {
            "status": "success",
            "result": last_result[:1000],
        })


# ── Scheduled runs ────────────────────────────────────────────


@celery_app.task(
    name="process_due_schedules",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def process_due_schedules() -> None:
    run_async(_process_due_schedules())


async def _can_schedule_run(
    db: AsyncSession, schedule: "AgentSchedule", user: User, agent: Agent,
) -> bool:
    """Pre-flight checks for scheduled run eligibility."""
    from app.core.llm_router import get_concurrent_limit, get_credit_cost, select_model, get_provider
    from sqlalchemy import func as sa_func

    # Resolve org for org agents
    sched_org: Organization | None = None
    if agent.org_id:
        org_res = await db.execute(
            select(Organization).where(Organization.id == agent.org_id, Organization.is_active == True)  # noqa: E712
        )
        sched_org = org_res.scalar_one_or_none()

    sched_tier = sched_org.tier if sched_org else user.tier

    # Check concurrent run limit
    active_count = (await db.execute(
        select(sa_func.count()).select_from(Run).where(
            Run.user_id == schedule.user_id,
            Run.status.in_(RunStatus.ACTIVE),
        )
    )).scalar() or 0

    if active_count >= get_concurrent_limit(sched_tier):
        logger.warning("Skipping schedule %s — user %s at concurrent limit", schedule.id, schedule.user_id)
        return False

    # Credit pre-check — check BYOK key matches agent's provider
    agent_model = select_model(sched_tier, agent.model_preference, schedule.task_description)
    byok_result = await db.execute(
        select(UserApiKey.id).where(
            UserApiKey.user_id == schedule.user_id,
            UserApiKey.provider == get_provider(agent_model),
            UserApiKey.is_active == True,  # noqa: E712
        ).limit(1)
    )
    has_byok = byok_result.scalar_one_or_none() is not None

    if not has_byok:
        available = sched_org.credits if sched_org else user.credits
        if available < get_credit_cost(agent_model):
            logger.warning("Skipping schedule %s — insufficient credits (%d)", schedule.id, available)
            return False

    return True


async def _process_due_schedules() -> None:
    """Poll for due schedules and enqueue agent runs."""
    from croniter import croniter
    import zoneinfo
    from app.models.agent_schedule import AgentSchedule

    # Distributed lock — prevent double-fire from concurrent workers
    redis_conn = await _get_redis()
    lock_acquired = await redis_conn.set("lock:process_due_schedules", "1", nx=True, ex=120)
    if not lock_acquired:
        logger.debug("process_due_schedules lock held by another worker, skipping")
        return

    now = datetime.now(timezone.utc)

    async with _get_session_factory()() as db:
        # DB-16: use `FOR UPDATE SKIP LOCKED` on the schedule rows so multiple
        # beat workers (rare but possible) don't double-fire the same row.
        # Without this, if processing exceeds the 120s Redis lock and a
        # second beat tick fires, the same schedule can run twice.
        result = await db.execute(
            select(AgentSchedule, User, Agent)
            .join(User, AgentSchedule.user_id == User.id)
            .join(Agent, AgentSchedule.agent_id == Agent.id)
            .where(
                AgentSchedule.is_active == True,  # noqa: E712
                AgentSchedule.next_run_at <= now,
                User.is_active == True,  # noqa: E712
                Agent.is_active == True,  # noqa: E712
            )
            .with_for_update(of=AgentSchedule, skip_locked=True)
        )
        rows = result.all()
        if rows:
            logger.info("schedules_processing count=%d", len(rows))

        for schedule, sched_user, schedule_agent in rows:
            try:
                if not await _can_schedule_run(db, schedule, sched_user, schedule_agent):
                    continue

                # Compute next run time
                tz = zoneinfo.ZoneInfo(schedule.timezone)
                cron = croniter(schedule.cron_expression, datetime.now(tz))
                next_run = cron.get_next(datetime).astimezone(timezone.utc)

                # Atomic claim: advance the schedule only if it is still due. The
                # per-row commit below drops the SELECT ... FOR UPDATE lock on the
                # remaining rows, so if the 120s Redis lock expires mid-batch a
                # second worker could re-select them. The `next_run_at <= now`
                # guard makes exactly one worker win the claim — the loser's
                # UPDATE matches no row and we skip, so no double-fire / charge.
                claim = await db.execute(
                    update(AgentSchedule)
                    .where(AgentSchedule.id == schedule.id, AgentSchedule.next_run_at <= now)
                    .values(
                        next_run_at=next_run,
                        last_run_at=now,
                        total_runs=AgentSchedule.total_runs + 1,
                    )
                    .returning(AgentSchedule.id)
                )
                if claim.fetchone() is None:
                    await db.commit()  # release; another worker already claimed it
                    continue

                # Create a run for this schedule
                run = Run(
                    agent_id=schedule.agent_id,
                    user_id=schedule.user_id,
                    task=schedule.task_description,
                    status=RunStatus.PENDING,
                    schedule_id=schedule.id,
                )
                db.add(run)

                await db.commit()
                await db.refresh(run)

                # Enqueue the agent task
                await asyncio.to_thread(run_agent_task.delay, run.id)

                logger.info(
                    "Scheduled run created: schedule=%s agent=%s run=%s",
                    schedule.id, schedule.agent_id, run.id,
                )
            except Exception:
                await db.rollback()
                logger.exception("Failed to process schedule %s", schedule.id)


# ── Upload cleanup (safety net) ───────────────────────────


# Past the longest legitimate run: the eval batch (55-min hard limit) is the max;
# every other task type is killed by Celery far sooner. So any run still active
# beyond this is orphaned (its worker died) and safe to reclaim — regardless of
# type (normal, approval, eval/A-B/workflow/delegation child).
_STUCK_RUN_REAP_AFTER_SECONDS = 3900  # 65 min
# Grace after a pending approval's own timeout for the worker to resume and
# finalize the run before the reaper treats it as orphaned.
_APPROVAL_RESUME_GRACE_SECONDS = 900  # 15 min


@celery_app.task(
    name="reap_stuck_runs",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def reap_stuck_runs_task() -> None:
    """Reclaim any run left PENDING/RUNNING by a dead worker (normal / approval /
    eval / A-B / workflow / delegation child). Marks them TIMEOUT and refunds any
    reserved credits. The threshold exceeds the longest legitimate run, so a live
    run is never touched."""
    run_async(_reap_stuck_runs())


async def _reap_stuck_runs() -> None:
    # Distributed lock — only one worker reaps at a time.
    redis_conn = await _get_redis()
    if not await redis_conn.set("lock:reap_stuck_runs", "1", nx=True, ex=120):
        logger.debug("Skipping reap_stuck_runs — another instance holds the lock")
        return

    cutoff = datetime.now(timezone.utc) - timedelta(seconds=_STUCK_RUN_REAP_AFTER_SECONDS)
    async with _get_session_factory()() as db:
        orphans = (
            await db.execute(
                select(Run)
                .where(
                    # Pending or running only — a paused (waiting_approval) run
                    # holds no worker; process_paused_runs owns those.
                    Run.status.in_(RunStatus.IN_PROGRESS),
                    # A resumed run restarts its clock (timeout_at is reset on
                    # resume), so an old run that was just resumed isn't reaped.
                    func.coalesce(Run.timeout_at, Run.created_at) < cutoff,
                )
                .limit(200)
            )
        ).scalars().all()

        if not orphans:
            return

        # Don't reap a run that is legitimately blocked waiting on a human
        # approval. A run with a still-pending approval whose own timeout — plus
        # a grace window for the worker to resume and finalize after expiry — has
        # not elapsed is alive, not orphaned. (Approval runs can extend their
        # engine deadline well past a normal run; see engine.py extra_timeout.)
        now = datetime.now(timezone.utc)
        run_ids = [r.id for r in orphans]
        live_approval_run_ids: set[str] = set()
        pending_approvals = (
            await db.execute(
                select(
                    ApprovalRequest.run_id,
                    ApprovalRequest.created_at,
                    ApprovalRequest.timeout_seconds,
                ).where(
                    ApprovalRequest.run_id.in_(run_ids),
                    ApprovalRequest.status == ApprovalStatus.PENDING,
                )
            )
        ).all()
        for ap_run_id, ap_created, ap_timeout in pending_approvals:
            deadline = ap_created + timedelta(
                seconds=(ap_timeout or 300) + _APPROVAL_RESUME_GRACE_SECONDS
            )
            if deadline > now:
                live_approval_run_ids.add(ap_run_id)
        orphans = [r for r in orphans if r.id not in live_approval_run_ids]
        if not orphans:
            return

        for run in orphans:
            # Refund a reservation if one was made (BYOK runs have none).
            await _refund_run_reservation(db, run)

            run.status = RunStatus.TIMEOUT
            run.resume_state = None
            run.error_message = "Run orphaned (worker ended); reclaimed by the stuck-run reaper"
            run.completed_at = datetime.now(timezone.utc)

        await db.commit()
        logger.warning("reaped_stuck_runs count=%d", len(orphans))


@celery_app.task(
    name="process_paused_runs",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def process_paused_runs_task() -> None:
    """Expire overdue approvals of paused runs and (re-)enqueue the resume of
    every paused run whose approval is no longer pending. The second part also
    recovers a decision whose resume task was lost (broker restart etc.)."""
    run_async(_process_paused_runs())


async def _process_paused_runs() -> None:
    redis_conn = await _get_redis()
    if not await redis_conn.set("lock:process_paused_runs", "1", nx=True, ex=55):
        logger.debug("Skipping process_paused_runs — another instance holds the lock")
        return

    async with _get_session_factory()() as db:
        paused_run_ids = select(Run.id).where(Run.status == RunStatus.WAITING_APPROVAL)

        # 1. Expire overdue approvals — paused runs only. Inline (non-suspending)
        #    waits expire their own approvals inside the engine.
        expired = (
            await db.execute(
                update(ApprovalRequest)
                .where(
                    ApprovalRequest.status == ApprovalStatus.PENDING,
                    ApprovalRequest.run_id.in_(paused_run_ids),
                    ApprovalRequest.created_at
                    + func.make_interval(0, 0, 0, 0, 0, 0, ApprovalRequest.timeout_seconds)
                    < func.now(),
                )
                .values(status=ApprovalStatus.EXPIRED)
                .returning(ApprovalRequest.id)
            )
        ).scalars().all()
        await db.commit()
        if expired:
            logger.info("paused_approvals_expired count=%d", len(expired))

        # 2. Paused runs with no pending approval left → resume.
        pending_exists = (
            select(ApprovalRequest.id)
            .where(
                ApprovalRequest.run_id == Run.id,
                ApprovalRequest.status == ApprovalStatus.PENDING,
            )
            .exists()
        )
        ready = (
            await db.execute(
                select(Run.id)
                .where(Run.status == RunStatus.WAITING_APPROVAL, ~pending_exists)
                .limit(200)
            )
        ).scalars().all()

    for run_id in ready:
        await asyncio.to_thread(resume_agent_run_task.delay, run_id)
    if ready:
        logger.info("paused_runs_resume_enqueued count=%d", len(ready))
    await _process_paused_workflow_runs()


async def _process_paused_workflow_runs() -> None:
    """The same for workflow runs paused at an approval step: expire overdue
    requests, and enqueue every paused run that has nothing left to wait for."""
    from app.models.workflow_run import WorkflowRun

    async with _get_session_factory()() as db:
        expired = (
            await db.execute(
                update(ApprovalRequest)
                .where(
                    ApprovalRequest.status == ApprovalStatus.PENDING,
                    ApprovalRequest.workflow_run_id.is_not(None),
                    ApprovalRequest.created_at
                    + func.make_interval(0, 0, 0, 0, 0, 0, ApprovalRequest.timeout_seconds)
                    < func.now(),
                )
                .values(status=ApprovalStatus.EXPIRED)
                .returning(ApprovalRequest.id)
            )
        ).scalars().all()
        await db.commit()
        if expired:
            logger.info("workflow_approvals_expired count=%d", len(expired))

        pending_exists = (
            select(ApprovalRequest.id)
            .where(
                ApprovalRequest.workflow_run_id == WorkflowRun.id,
                ApprovalRequest.status == ApprovalStatus.PENDING,
            )
            .exists()
        )
        ready = (
            await db.execute(
                select(WorkflowRun.id)
                .where(WorkflowRun.status == RunStatus.WAITING_APPROVAL, ~pending_exists)
                .limit(200)
            )
        ).scalars().all()
    for workflow_run_id in ready:
        await asyncio.to_thread(run_workflow_task.delay, workflow_run_id)
    if ready:
        logger.info("paused_workflow_runs_resume_enqueued count=%d", len(ready))


@celery_app.task(
    name="cleanup_orphan_uploads",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def cleanup_orphan_uploads_task() -> None:
    """Remove orphaned upload directories — files stored for a run or A/B
    test that was never created (failed request). Hourly safety net."""
    run_async(_cleanup_orphan_uploads())


async def _cleanup_orphan_uploads() -> None:
    import os
    import shutil
    import time

    # Distributed lock — prevent concurrent cleanup from multiple workers
    redis_conn = await _get_redis()
    lock_key = "lock:cleanup_orphan_uploads"
    if not await redis_conn.set(lock_key, "1", nx=True, ex=120):
        logger.debug("Skipping cleanup_orphan_uploads — another instance holds the lock")
        return

    # Only true orphans: files uploaded for a run (or A/B test) that was never
    # created — the upload endpoints store files before inserting the row, and
    # a failed request leaves them behind. Directories of existing runs hold
    # the run's attachments and generated files (images, audio, documents);
    # they live as long as the run and are removed with it (delete_run_files).
    # Long-lived storage (kb, avatar) and unknown names are never touched.
    def _stale_dirs() -> list[tuple[str, str]]:
        upload_dir = settings.UPLOAD_DIR
        if not os.path.exists(upload_dir):
            return []
        cutoff = time.time() - 3600  # older than 1 hour: the request is long over
        stale: list[tuple[str, str]] = []
        for user_dir in os.scandir(upload_dir):
            if not user_dir.is_dir():
                continue
            for run_dir in os.scandir(user_dir.path):
                if run_dir.is_dir() and run_dir.name not in ("kb", "avatar") \
                        and run_dir.stat().st_mtime < cutoff:
                    stale.append((run_dir.name, run_dir.path))
        return stale

    stale = await asyncio.to_thread(_stale_dirs)
    run_names = [name for name, _ in stale if not name.startswith("ab_")]
    ab_names = [name.removeprefix("ab_") for name, _ in stale if name.startswith("ab_")]
    from app.models.ab_test import ABTest
    async with _get_session_factory()() as db:
        live_runs = set((await db.execute(select(Run.id).where(Run.id.in_(run_names)))).scalars()) \
            if run_names else set()
        live_tests = set((await db.execute(select(ABTest.id).where(ABTest.id.in_(ab_names)))).scalars()) \
            if ab_names else set()

    def _orphan(name: str) -> bool:
        if name.startswith("ab_"):
            return name.removeprefix("ab_") not in live_tests
        try:
            uuid.UUID(name)
        except ValueError:
            return False  # not a run directory — leave it alone
        return name not in live_runs

    def _do_cleanup() -> int:
        cleaned = 0
        for name, path in stale:
            if _orphan(name):
                shutil.rmtree(path, ignore_errors=True)
                cleaned += 1
        return cleaned

    cleaned = await asyncio.to_thread(_do_cleanup)

    if cleaned:
        logger.info("cleanup_orphan_uploads removed=%d", cleaned)


# ── Audit log retention ────────────────────────────────────

_AUDIT_LOG_RETENTION_DAYS = 180


@celery_app.task(
    name="prune_audit_logs",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def prune_audit_logs_task() -> None:
    """Delete audit-log entries older than the retention window. Audit logs are
    security telemetry — useful recent, pure cost forever — so they're capped by age."""
    run_async(_prune_audit_logs())


async def _prune_audit_logs() -> None:
    from app.models.audit_log import AuditLog

    # Distributed lock — only one worker prunes per cycle.
    redis_conn = await _get_redis()
    if not await redis_conn.set("lock:prune_audit_logs", "1", nx=True, ex=300):
        logger.debug("Skipping prune_audit_logs — another instance holds the lock")
        return

    cutoff = datetime.now(timezone.utc) - timedelta(days=_AUDIT_LOG_RETENTION_DAYS)
    async with _get_session_factory()() as db:
        result = await db.execute(
            delete(AuditLog).where(AuditLog.created_at < cutoff)
        )
        await db.commit()
        deleted = result.rowcount or 0

    if deleted:
        logger.info("prune_audit_logs removed=%d older_than_days=%d", deleted, _AUDIT_LOG_RETENTION_DAYS)


# ── Knowledge Base document processing ─────────────────────

_KB_SAFE_ERRORS: dict[type, str] = {
    EmbeddingError: "The embedding service is temporarily unavailable. Please retry processing in a few minutes.",
    FileNotFoundError: "The uploaded file could not be found. Please re-upload the document.",
    PermissionError: "Permission denied when reading the file. Please re-upload the document.",
    UnicodeDecodeError: "The file contains characters that could not be decoded. Please ensure the file is UTF-8 encoded.",
    ValueError: "The file content could not be processed. Please check the file format and try again.",
}


def _kb_error_message(exc: Exception) -> str:
    """Return a user-safe error message for KB document processing failures."""
    for exc_type, msg in _KB_SAFE_ERRORS.items():
        if isinstance(exc, exc_type):
            return msg
    return "Failed to process the document. Please try again or upload a different file."


@celery_app.task(
    name="process_kb_document",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    # DB-17: large PDFs / many embeddings can take longer than the global
    # 11min cap. Override per-task.
    soft_time_limit=1500,
    time_limit=1800,
)
def process_kb_document_task(self, doc_id: str) -> None:
    run_async(_process_kb_document(doc_id))


async def _extract_kb_text(doc) -> tuple[str, str]:
    """Text of a KB document from storage, and the content type to chunk it as
    (Word and HTML become Markdown — core/kb_loaders.py)."""
    if doc.content_type == "application/pdf":
        from app.utils.storage import read_pdf_file
        text = await asyncio.to_thread(read_pdf_file, doc.storage_path, max_pages=50, max_chars=200_000)
        return text, doc.content_type
    from app.schemas.knowledge_base import LOADED_DOCUMENT_TYPES
    if doc.content_type in LOADED_DOCUMENT_TYPES:
        from app.core import kb_loaders
        from app.utils.storage import read_file_bytes

        def _load() -> str:
            data = read_file_bytes(doc.storage_path)
            return kb_loaders.to_markdown(data, doc.content_type, max_chars=200_000)
        return await asyncio.to_thread(_load), "text/markdown"
    from app.utils.storage import read_text_file
    text = await asyncio.to_thread(read_text_file, doc.storage_path, max_chars=200_000)
    return text, doc.content_type


async def _process_kb_document(doc_id: str) -> None:
    from app.models.kb_document import KBDocument, KBDocumentStatus
    from app.models.knowledge_base import KnowledgeBase
    from app.core.kb import store_chunks

    async with _get_session_factory()() as db:
        result = await db.execute(select(KBDocument).where(KBDocument.id == doc_id))
        doc = result.scalar_one_or_none()
        if not doc:
            return

        # Mark as processing
        doc.status = KBDocumentStatus.PROCESSING
        await db.commit()

        try:
            text, chunk_as = await _extract_kb_text(doc)

            if not text or not text.strip():
                doc.status = KBDocumentStatus.ERROR
                doc.error_message = "No text content could be extracted from the file"
                await db.commit()
                return

            # Structure-aware chunks + situating context (contextual retrieval)
            chunks = chunk_document(text, chunk_as)
            if not chunks:
                doc.status = KBDocumentStatus.ERROR
                doc.error_message = "Text extraction produced no usable chunks"
                await db.commit()
                return

            contexts = await contextualize(text, chunks, title=doc.filename)

            # Embed + store chunks in Postgres (pgvector)
            stored = await store_chunks(
                db, doc.kb_id, doc.id, [c.text for c in chunks], title=doc.filename, contexts=contexts,
            )

            # Update document status
            doc.chunk_count = stored
            doc.status = KBDocumentStatus.READY
            doc.error_message = None

            # Update KB total_documents count
            from sqlalchemy import update as sa_update
            await db.execute(
                sa_update(KnowledgeBase)
                .where(KnowledgeBase.id == doc.kb_id)
                .values(
                    total_documents=KnowledgeBase.total_documents + 1,
                    total_size_bytes=KnowledgeBase.total_size_bytes + doc.size_bytes,
                )
            )
            await db.commit()

            logger.info(
                "kb_doc_processed doc=%s kb=%s chunks=%d size=%d",
                doc.id, doc.kb_id, stored, doc.size_bytes,
            )

        except Exception as exc:
            logger.error("kb_doc_processing_failed doc=%s: %s", doc_id, exc, exc_info=True)
            doc.status = KBDocumentStatus.ERROR
            doc.error_message = _kb_error_message(exc)
            await db.commit()


# ── RAG re-index ──────────────────────────────────────────────


@celery_app.task(
    name="reindex_rag",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    soft_time_limit=3300,
    time_limit=3540,
)
def reindex_rag_task() -> dict:
    """Re-embed RAG data whose vectors are missing or were produced by a
    different embedding model (after a provider/model change or a storage
    migration). Idempotent and resumable: already-current rows are skipped."""
    return run_async(_reindex_rag())


async def _reindex_rag() -> dict:
    from app.core import embeddings
    from app.core.kb import store_chunks
    from app.models.agent_memory import AgentMemory
    from app.models.kb_chunk import KBChunk
    from app.models.kb_document import KBDocument, KBDocumentStatus
    from app.models.knowledge_base import KnowledgeBase

    model = embeddings.model_id()
    stats = {"documents": 0, "documents_failed": 0, "chunks": 0, "memories": 0, "memories_failed": 0}

    async with _get_session_factory()() as db:
        # Documents of live KBs that have no chunk embedded with the current
        # model — whatever their status, so a document that failed earlier
        # (e.g. the embedding provider was down) is retried too.
        current = select(KBChunk.doc_id).where(KBChunk.embedding_model == model)
        doc_ids = (
            await db.execute(
                select(KBDocument.id)
                .join(KnowledgeBase, KnowledgeBase.id == KBDocument.kb_id)
                .where(KnowledgeBase.is_active.is_(True), KBDocument.id.not_in(current))
            )
        ).scalars().all()

        for doc_id in doc_ids:
            doc = await db.get(KBDocument, doc_id)
            was_ready = doc.status == KBDocumentStatus.READY
            try:
                text, chunk_as = await _extract_kb_text(doc)
                chunks = chunk_document(text or "", chunk_as)
                if not chunks:
                    raise ValueError("no usable text")
                contexts = await contextualize(text, chunks, title=doc.filename)
                stored = await store_chunks(
                    db, doc.kb_id, doc.id, [c.text for c in chunks], title=doc.filename, contexts=contexts,
                )
                doc.chunk_count = stored
                doc.status = KBDocumentStatus.READY
                doc.error_message = None
                await db.commit()
                stats["documents"] += 1
                stats["chunks"] += stored
            except Exception as exc:
                await db.rollback()
                doc = await db.get(KBDocument, doc_id)
                if was_ready or doc.status != KBDocumentStatus.ERROR:
                    # It has no searchable index — say so.
                    doc.status = KBDocumentStatus.ERROR
                    doc.error_message = _kb_error_message(exc)
                    doc.chunk_count = 0
                    await db.commit()
                stats["documents_failed"] += 1
                logger.warning("reindex_doc_failed doc=%s err=%s", doc_id, type(exc).__name__)

        # KB counters only count READY documents; recompute them from the
        # documents themselves so status changes above (and any earlier
        # drift) can't leave them wrong.
        if doc_ids:
            ready = (
                select(
                    func.count(KBDocument.id),
                    func.coalesce(func.sum(KBDocument.size_bytes), 0),
                )
                .where(KBDocument.kb_id == KnowledgeBase.id, KBDocument.status == KBDocumentStatus.READY)
            )
            await db.execute(
                update(KnowledgeBase)
                .where(KnowledgeBase.is_active.is_(True))
                .values(
                    total_documents=ready.with_only_columns(func.count(KBDocument.id)).scalar_subquery(),
                    total_size_bytes=ready.with_only_columns(
                        func.coalesce(func.sum(KBDocument.size_bytes), 0)
                    ).scalar_subquery(),
                )
            )
            await db.commit()

        # Memories without a current-model vector, in embedding-sized batches.
        while True:
            rows = (
                await db.execute(
                    select(AgentMemory)
                    .where(or_(AgentMemory.embedding.is_(None), AgentMemory.embedding_model != model))
                    .order_by(AgentMemory.created_at)
                    .limit(64)
                )
            ).scalars().all()
            if not rows:
                break
            try:
                vectors = await embeddings.embed([r.content for r in rows], "document")
            except Exception as exc:
                logger.warning("reindex_memories_failed batch=%d err=%s", len(rows), type(exc).__name__)
                stats["memories_failed"] += len(rows)
                break  # provider down — stop; the next run resumes here
            for row, vec in zip(rows, vectors):
                row.embedding = vec
                row.embedding_model = model
            await db.commit()
            stats["memories"] += len(rows)

        # Learned examples without a current-model vector.
        from app.models.agent_example import AgentExample
        while True:
            rows = (
                await db.execute(
                    select(AgentExample)
                    .where(or_(AgentExample.embedding.is_(None), AgentExample.embedding_model != model))
                    .limit(64)
                )
            ).scalars().all()
            if not rows:
                break
            try:
                vectors = await embeddings.embed([r.task for r in rows], "document")
            except Exception as exc:
                logger.warning("reindex_examples_failed batch=%d err=%s", len(rows), type(exc).__name__)
                stats["examples_failed"] = stats.get("examples_failed", 0) + len(rows)
                break
            for row, vec in zip(rows, vectors):
                row.embedding = vec
                row.embedding_model = model
            await db.commit()
            stats["examples"] = stats.get("examples", 0) + len(rows)

    logger.info("reindex_rag_done %s", stats)
    return stats


# ── Email digests ─────────────────────────────────────────────


@celery_app.task(
    name="send_email_digests",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def send_email_digests_task() -> None:
    """Send daily/weekly email digest summaries to opted-in users.

    Runs every hour via Beat. Internally checks:
    - Daily digest: fires once per day at 9:00 UTC
    - Weekly digest: fires on Monday at 9:00 UTC
    """
    run_async(_send_email_digests())


async def _send_email_digests() -> None:
    from html import escape
    from app.utils.email import send_email

    # Distributed lock — prevent concurrent digest sends from multiple workers
    redis_conn = await _get_redis()
    lock_key = "lock:send_email_digests"
    if not await redis_conn.set(lock_key, "1", nx=True, ex=120):
        logger.debug("Skipping send_email_digests — another instance holds the lock")
        return

    now = datetime.now(timezone.utc)

    # Only fire at 9:00 UTC hour
    if now.hour != 9:
        return

    async with _get_session_factory()() as db:
        try:
            # Determine which digest types to send this hour
            digest_types = ["daily"]
            if now.weekday() == 0:  # Monday
                digest_types.append("weekly")

            # Fetch opted-in users in keyset-paginated batches, selecting only the
            # columns the digest needs — so a large user base never loads every
            # full User row into memory at once. Row objects still expose
            # .id/.email/.email_digest by attribute, so the body is unchanged.
            _DIGEST_BATCH = 500
            last_id = ""
            while True:
                batch_result = await db.execute(
                    select(User.id, User.email, User.email_digest).where(
                        User.email_digest.in_(digest_types),
                        User.email_notifications.is_(True),
                        User.email.isnot(None),
                        User.is_active.is_(True),
                        User.id > last_id,
                    ).order_by(User.id.asc()).limit(_DIGEST_BATCH)
                )
                users = batch_result.all()
                if not users:
                    break
                last_id = users[-1].id

                for user in users:
                    try:
                        # Determine time window
                        if user.email_digest == "weekly":
                            since = now - timedelta(days=7)
                        else:
                            since = now - timedelta(days=1)

                        # Fetch completed runs in the window
                        runs_result = await db.execute(
                            select(Run).where(
                                Run.user_id == user.id,
                                Run.completed_at >= since,
                                Run.status.in_(RunStatus.TERMINAL),
                            ).order_by(Run.completed_at.desc()).limit(50)
                        )
                        runs = runs_result.scalars().all()

                        if not runs:
                            continue

                        # Build summary counts
                        completed = sum(1 for r in runs if r.status == RunStatus.SUCCESS)
                        failed = sum(1 for r in runs if r.status == RunStatus.ERROR)
                        timed_out = sum(1 for r in runs if r.status == RunStatus.TIMEOUT)
                        total = len(runs)

                        period = "week" if user.email_digest == "weekly" else "day"
                        subject = f"AgentForge {period.title()}ly Digest — {total} run{'s' if total != 1 else ''}"

                        # Build HTML email
                        rows = ""
                        for r in runs[:20]:
                            status_color = {
                                RunStatus.SUCCESS: "#10b981",
                                RunStatus.ERROR: "#ef4444",
                                RunStatus.TIMEOUT: "#f59e0b",
                            }.get(r.status, "#6b7280")
                            task_preview = escape((r.task or "")[:80])
                            rows += (
                                f'<tr>'
                                f'<td style="padding:8px 12px;border-bottom:1px solid #e5e7eb">{task_preview}</td>'
                                f'<td style="padding:8px 12px;border-bottom:1px solid #e5e7eb;color:{status_color};font-weight:600">{r.status}</td>'
                                f'</tr>'
                            )

                        html = f"""
                        <div style="font-family:-apple-system,sans-serif;max-width:600px;margin:0 auto">
                          <h2 style="color:#111827">Your {period}ly digest</h2>
                          <p style="color:#6b7280">Here's a summary of your agent runs from the past {period}.</p>

                          <div style="display:flex;gap:16px;margin:20px 0">
                            <div style="background:#ecfdf5;padding:12px 16px;border-radius:8px;flex:1;text-align:center">
                              <div style="font-size:24px;font-weight:700;color:#10b981">{completed}</div>
                              <div style="font-size:12px;color:#6b7280">Completed</div>
                            </div>
                            <div style="background:#fef2f2;padding:12px 16px;border-radius:8px;flex:1;text-align:center">
                              <div style="font-size:24px;font-weight:700;color:#ef4444">{failed}</div>
                              <div style="font-size:12px;color:#6b7280">Failed</div>
                            </div>
                            <div style="background:#fffbeb;padding:12px 16px;border-radius:8px;flex:1;text-align:center">
                              <div style="font-size:24px;font-weight:700;color:#f59e0b">{timed_out}</div>
                              <div style="font-size:12px;color:#6b7280">Timed Out</div>
                            </div>
                          </div>

                          <table style="width:100%;border-collapse:collapse;font-size:14px">
                            <thead>
                              <tr style="background:#f9fafb">
                                <th style="padding:8px 12px;text-align:left;font-weight:600">Task</th>
                                <th style="padding:8px 12px;text-align:left;font-weight:600">Status</th>
                              </tr>
                            </thead>
                            <tbody>{rows}</tbody>
                          </table>

                          <p style="margin-top:24px">
                            <a href="{settings.FRONTEND_URL}/runs"
                               style="display:inline-block;padding:10px 20px;background:#6366f1;color:#fff;border-radius:8px;text-decoration:none;font-weight:500">
                              View all runs
                            </a>
                          </p>

                          <p style="margin-top:24px;font-size:12px;color:#9ca3af">
                            You're receiving this because you enabled {period}ly digests.
                            <a href="{settings.FRONTEND_URL}/settings/notifications">Manage preferences</a>
                          </p>
                        </div>
                        """

                        await send_email(user.email, subject, html)
                        logger.info("Email digest sent to user=%s type=%s runs=%d", user.id, user.email_digest, total)

                    except Exception:
                        logger.exception("Failed to send digest to user %s", user.id)

        except Exception:
            logger.exception("Failed to process email digests")


# ── Scheduled analytics reports ────────────────────────────────


@celery_app.task(
    name="send_reports",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def send_reports_task() -> None:
    """Email scheduled analytics reports (weekly/monthly) to opted-in users."""
    run_async(_send_reports())


async def _send_reports() -> None:
    redis_conn = await _get_redis()
    if not await redis_conn.set("lock:send_reports", "1", nx=True, ex=120):
        logger.debug("Skipping send_reports — another instance holds the lock")
        return

    now = datetime.now(timezone.utc)
    if now.hour != 9:  # fire once per day, 9:00 UTC
        return

    # Weekly reports on Monday; monthly on the 1st. A user has a single frequency,
    # so each opted-in user is selected (and emailed) at most once per run.
    frequencies: list[str] = []
    if now.weekday() == 0:
        frequencies.append("weekly")
    if now.day == 1:
        frequencies.append("monthly")
    if not frequencies:
        return

    async with _get_session_factory()() as db:
        try:
            users = (
                await db.execute(
                    select(User).where(
                        User.email_report_frequency.in_(frequencies),
                        User.email_notifications.is_(True),
                        User.email.isnot(None),
                        User.is_active.is_(True),
                    )
                )
            ).scalars().all()
            if not users:
                return

            for user in users:
                try:
                    freq = user.email_report_frequency
                    days = 7 if freq == "weekly" else 30
                    since = now - timedelta(days=days)

                    agg = (
                        await db.execute(
                            select(
                                func.count().label("total"),
                                func.coalesce(func.sum(case((Run.status == RunStatus.SUCCESS, 1), else_=0)), 0).label("success"),
                                func.coalesce(func.sum(Run.total_cost), 0).label("cost"),
                                func.coalesce(func.sum(Run.credits_used), 0).label("credits"),
                            ).where(Run.user_id == user.id, Run.created_at >= since)
                        )
                    ).one()
                    if not agg.total:
                        continue  # no activity → skip

                    top = (
                        await db.execute(
                            select(
                                Agent.name,
                                func.count().label("runs"),
                                func.coalesce(func.sum(Run.total_cost), 0).label("cost"),
                                func.coalesce(func.sum(Run.credits_used), 0).label("credits"),
                            )
                            .join(Agent, Run.agent_id == Agent.id)
                            .where(Run.user_id == user.id, Run.created_at >= since)
                            .group_by(Agent.id, Agent.name)
                            .order_by(func.coalesce(func.sum(Run.total_cost), 0).desc())
                            .limit(5)
                        )
                    ).all()

                    period = "Weekly" if freq == "weekly" else "Monthly"
                    success_rate = round(100 * agg.success / agg.total) if agg.total else 0
                    subject = f"AgentForge {period} Report — {agg.total} run{'s' if agg.total != 1 else ''}, {agg.credits} credits"

                    agent_rows = "".join(
                        f'<tr>'
                        f'<td style="padding:8px 12px;border-bottom:1px solid #e5e7eb">{html_escape(t.name or "—")}</td>'
                        f'<td style="padding:8px 12px;border-bottom:1px solid #e5e7eb;text-align:right">{t.runs}</td>'
                        f'<td style="padding:8px 12px;border-bottom:1px solid #e5e7eb;text-align:right">${float(t.cost):.4f}</td>'
                        f'<td style="padding:8px 12px;border-bottom:1px solid #e5e7eb;text-align:right">{t.credits}</td>'
                        f'</tr>'
                        for t in top
                    )

                    html = f"""
                    <div style="font-family:-apple-system,sans-serif;max-width:640px;margin:0 auto">
                      <h2 style="color:#111827">Your {period.lower()} report</h2>
                      <p style="color:#6b7280">Activity from the past {days} days.</p>

                      <div style="display:flex;gap:16px;margin:20px 0">
                        <div style="background:#eef2ff;padding:12px 16px;border-radius:8px;flex:1;text-align:center">
                          <div style="font-size:24px;font-weight:700;color:#6366f1">{agg.total}</div>
                          <div style="font-size:12px;color:#6b7280">Runs</div>
                        </div>
                        <div style="background:#ecfdf5;padding:12px 16px;border-radius:8px;flex:1;text-align:center">
                          <div style="font-size:24px;font-weight:700;color:#10b981">{success_rate}%</div>
                          <div style="font-size:12px;color:#6b7280">Success</div>
                        </div>
                        <div style="background:#fffbeb;padding:12px 16px;border-radius:8px;flex:1;text-align:center">
                          <div style="font-size:24px;font-weight:700;color:#f59e0b">{agg.credits}</div>
                          <div style="font-size:12px;color:#6b7280">Credits</div>
                        </div>
                      </div>

                      <h3 style="color:#111827;font-size:15px;margin-bottom:8px">Top agents by cost</h3>
                      <table style="width:100%;border-collapse:collapse;font-size:14px">
                        <thead>
                          <tr style="background:#f9fafb">
                            <th style="padding:8px 12px;text-align:left;font-weight:600">Agent</th>
                            <th style="padding:8px 12px;text-align:right;font-weight:600">Runs</th>
                            <th style="padding:8px 12px;text-align:right;font-weight:600">Cost</th>
                            <th style="padding:8px 12px;text-align:right;font-weight:600">Credits</th>
                          </tr>
                        </thead>
                        <tbody>{agent_rows}</tbody>
                      </table>

                      <p style="margin-top:24px">
                        <a href="{settings.FRONTEND_URL}/analytics"
                           style="display:inline-block;padding:10px 20px;background:#6366f1;color:#fff;border-radius:8px;text-decoration:none;font-weight:500">
                          Open analytics
                        </a>
                      </p>
                      <p style="margin-top:24px;font-size:12px;color:#9ca3af">
                        You're receiving this because you enabled {period.lower()} reports.
                        <a href="{settings.FRONTEND_URL}/settings/notifications">Manage preferences</a>
                      </p>
                    </div>
                    """

                    await send_email(user.email, subject, html)
                    logger.info("Report sent user=%s freq=%s runs=%d", user.id, freq, agg.total)
                except Exception:
                    logger.exception("Failed to send report to user %s", user.id)
        except Exception:
            logger.exception("Failed to process scheduled reports")


# ── Alert rule evaluation ──────────────────────────────────────


@celery_app.task(
    name="evaluate_alert_rules",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def evaluate_alert_rules_task() -> None:
    """Evaluate all active alert rules and fire notifications when thresholds are crossed."""
    run_async(_evaluate_alert_rules())


async def _evaluate_alert_rules() -> None:
    from app.models.alert_rule import AlertEvent, AlertRule

    redis_conn = await _get_redis()
    lock_key = "lock:evaluate_alert_rules"
    if not await redis_conn.set(lock_key, "1", nx=True, ex=300):
        logger.debug("Skipping evaluate_alert_rules — another instance holds the lock")
        return

    try:
        now = datetime.now(timezone.utc)

        async with _get_session_factory()() as db:
            try:
                # Fetch all active rules with user email for notifications
                result = await db.execute(
                    select(AlertRule, User.email, Agent.name)
                    .join(User, AlertRule.user_id == User.id)
                    .outerjoin(Agent, AlertRule.agent_id == Agent.id)
                    .where(AlertRule.is_active.is_(True), User.is_active.is_(True))
                )
                rows = result.all()

                if not rows:
                    return

                fired = 0
                pending_emails: list[tuple[str, str, str]] = []  # (to, subject, html)
                for rule, user_email, agent_name in rows:
                    try:
                        # Cooldown check
                        if rule.last_triggered_at:
                            cooldown_end = rule.last_triggered_at + timedelta(minutes=rule.cooldown_minutes)
                            if now < cooldown_end:
                                continue

                        # Compute metric value
                        metric_value = await _compute_metric(db, rule, now)
                        if metric_value is None:
                            continue

                        # Check threshold
                        if not _check_threshold(metric_value, rule.operator, rule.threshold):
                            continue

                        # Fire alert
                        label = agent_name or "All agents"
                        message = _build_alert_message(rule.metric, metric_value, rule.operator, rule.threshold, label)

                        event = AlertEvent(
                            rule_id=rule.id,
                            user_id=rule.user_id,
                            agent_id=rule.agent_id,
                            metric=rule.metric,
                            metric_value=metric_value,
                            threshold=rule.threshold,
                            operator=rule.operator,
                            message=message,
                        )
                        db.add(event)

                        # Update cooldown
                        rule.last_triggered_at = now

                        # In-app notification
                        if rule.channel_in_app:
                            notif = Notification(
                                user_id=rule.user_id,
                                agent_id=rule.agent_id,
                                event="alert_triggered",
                                title=f"Alert: {rule.name}",
                                body=message,
                            )
                            db.add(notif)

                        # Queue email notification (sent after commit)
                        if rule.channel_email and user_email:
                            frontend_url = html_escape(settings.FRONTEND_URL)
                            html = f"""
                            <div style="font-family:-apple-system,sans-serif;max-width:500px;margin:0 auto">
                              <h2 style="color:#ef4444">Alert Triggered</h2>
                              <p style="font-weight:600;font-size:16px">{html_escape(rule.name)}</p>
                              <p style="color:#6b7280">{html_escape(message)}</p>
                              <p style="margin-top:20px">
                                <a href="{frontend_url}/alerts"
                                   style="display:inline-block;padding:10px 20px;background:#6366f1;color:#fff;border-radius:8px;text-decoration:none">
                                  View Alerts
                                </a>
                              </p>
                            </div>
                            """
                            pending_emails.append((user_email, f"AgentForge Alert: {rule.name}", html))

                        fired += 1
                        logger.info("alert_fired rule=%s metric=%s value=%.2f threshold=%.2f",
                                    rule.id, rule.metric, metric_value, rule.threshold)

                    except Exception:
                        logger.warning("alert_eval_error rule=%s", rule.id, exc_info=True)

                await db.commit()

                # Send emails concurrently after commit so slow SMTP doesn't block
                if pending_emails:
                    results = await asyncio.gather(
                        *(send_email(to, subj, html) for to, subj, html in pending_emails),
                        return_exceptions=True,
                    )
                    for i, exc in enumerate(results):
                        if isinstance(exc, Exception):
                            logger.warning("Failed to send alert email to=%s", pending_emails[i][0], exc_info=exc)

                if fired:
                    logger.info("alert_evaluation_complete fired=%d total_rules=%d", fired, len(rows))

            except Exception:
                logger.exception("Failed to evaluate alert rules")
    finally:
        # Release lock so next beat invocation can run at the intended 120s interval
        await redis_conn.delete(lock_key)


async def _compute_metric(db: AsyncSession, rule: "AlertRule", now: datetime) -> float | None:
    """Compute the metric value for a given rule."""
    from sqlalchemy import func as sa_func
    from app.models.alert_rule import AlertMetric, AlertRule  # noqa: F811

    window_start = now - timedelta(minutes=rule.window_minutes)
    agent_filter = (Run.agent_id == rule.agent_id) if rule.agent_id else (Run.user_id == rule.user_id)

    if rule.metric == AlertMetric.ERROR_RATE:
        result = await db.execute(
            select(
                sa_func.count().label("total"),
                sa_func.count(case(
                    (Run.status.in_([RunStatus.ERROR, RunStatus.TIMEOUT]), 1)
                )).label("errors"),
            ).where(
                agent_filter,
                Run.user_id == rule.user_id,
                Run.created_at >= window_start,
                Run.status.in_(RunStatus.TERMINAL),
            )
        )
        row = result.one()
        if row.total == 0:
            return None
        return (row.errors / row.total) * 100  # percentage

    if rule.metric == AlertMetric.CONSECUTIVE_FAILURES:
        result = await db.execute(
            select(Run.status).where(
                agent_filter,
                Run.user_id == rule.user_id,
                Run.status.in_(RunStatus.TERMINAL),
            ).order_by(Run.completed_at.desc()).limit(20)
        )
        statuses = [r[0] for r in result.all()]
        count = 0
        for s in statuses:
            if s in (RunStatus.ERROR, RunStatus.TIMEOUT):
                count += 1
            else:
                break
        return float(count) if count > 0 else None

    if rule.metric == AlertMetric.COST_PER_DAY:
        day_start = now - timedelta(hours=24)
        result = await db.execute(
            select(sa_func.coalesce(sa_func.sum(Run.total_cost), 0.0)).where(
                agent_filter,
                Run.user_id == rule.user_id,
                Run.created_at >= day_start,
            )
        )
        return float(result.scalar() or 0.0)

    if rule.metric == AlertMetric.AVG_DURATION:
        result = await db.execute(
            select(sa_func.avg(Run.duration_ms)).where(
                agent_filter,
                Run.user_id == rule.user_id,
                Run.created_at >= window_start,
                Run.status.in_(RunStatus.TERMINAL),
                Run.duration_ms.isnot(None),
            )
        )
        val = result.scalar()
        return float(val) if val is not None else None

    if rule.metric == AlertMetric.RUN_COUNT:
        result = await db.execute(
            select(sa_func.count()).select_from(Run).where(
                agent_filter,
                Run.user_id == rule.user_id,
                Run.created_at >= window_start,
            )
        )
        return float(result.scalar() or 0)

    return None


def _check_threshold(value: float, operator: str, threshold: float) -> bool:
    """Check if value crosses threshold."""
    from app.models.alert_rule import AlertOperator

    if operator == AlertOperator.GT:
        return value > threshold
    if operator == AlertOperator.GTE:
        return value >= threshold
    if operator == AlertOperator.LT:
        return value < threshold
    if operator == AlertOperator.LTE:
        return value <= threshold
    return False


_METRIC_LABELS = {
    "error_rate": "Error rate",
    "consecutive_failures": "Consecutive failures",
    "cost_per_day": "Daily cost",
    "avg_duration": "Avg duration",
    "run_count": "Run count",
}

_OPERATOR_LABELS = {
    "gt": ">",
    "gte": ">=",
    "lt": "<",
    "lte": "<=",
}


def _build_alert_message(metric: str, value: float, operator: str, threshold: float, agent_label: str) -> str:
    metric_label = _METRIC_LABELS.get(metric, metric)
    op_label = _OPERATOR_LABELS.get(operator, operator)

    if metric == "error_rate":
        val_str = f"{value:.1f}%"
        thr_str = f"{threshold:.1f}%"
    elif metric == "cost_per_day":
        val_str = f"${value:.4f}"
        thr_str = f"${threshold:.4f}"
    elif metric == "avg_duration":
        val_str = f"{value:.0f}ms"
        thr_str = f"{threshold:.0f}ms"
    else:
        val_str = f"{value:.0f}"
        thr_str = f"{threshold:.0f}"

    return f"{metric_label} for {agent_label} is {val_str} ({op_label} {thr_str} threshold)"


# ── A/B testing tasks ────────────────────────────────────────────


@celery_app.task(
    name="run_ab_test",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 2},
    # Runs up to variants×tasks child runs sequentially → needs more than the
    # default 600s/660s. Idempotency guard prevents re-execution on retry.
    soft_time_limit=2400,
    time_limit=2700,
)
def run_ab_test_task(self, test_id: str) -> None:
    """Execute all variants × tasks for an A/B test sequentially."""
    from app.core.metrics import task_duration_seconds
    with task_duration_seconds.labels("run_ab_test").time():
        run_async(_run_ab_test(test_id))


async def _run_ab_test(test_id: str) -> None:
    from app.models.ab_test import ABTest, ABTestRun, ABTestStatus, ABTestVariant
    from app.core.engine import AgentEngine, TIMEOUT_SECONDS as ENGINE_TIMEOUT

    redis_conn = await _get_redis()

    async with _get_session_factory()() as db:
        # Load test + agent + user
        result = await db.execute(
            select(ABTest, Agent, User)
            .outerjoin(Agent, ABTest.agent_id == Agent.id)
            .outerjoin(User, ABTest.user_id == User.id)
            .where(ABTest.id == test_id)
        )
        row = result.one_or_none()
        if not row:
            return
        test, agent, user = row

        if not agent or not user:
            test.status = ABTestStatus.FAILED
            test.error_message = "Agent or user not found"
            await db.commit()
            return

        # REL-6: detach the Agent ORM object so per-variant prompt overrides
        # below are kept in memory only — without expunge, intermediate
        # db.commit() calls persist the variant prompt to the real Agent row
        # and concurrent readers briefly see wrong data.
        db.expunge(agent)

        if test.status != ABTestStatus.RUNNING:
            return

        # Load variants
        variants_result = await db.execute(
            select(ABTestVariant)
            .where(ABTestVariant.test_id == test_id)
            .order_by(ABTestVariant.variant_order)
        )
        variants = variants_result.scalars().all()

        if not variants:
            test.status = ABTestStatus.FAILED
            test.error_message = "No variants found"
            await db.commit()
            return

        # Mark test as started
        test.started_at = func.now()
        await db.commit()

        # Helper to publish WebSocket events for this A/B test
        ab_channel = f"ab_test:{test_id}"

        async def ab_publish(event: str, data: dict) -> None:
            await _publish(redis_conn, ab_channel, event, data)

        from app.core.llm_router import select_model, get_credit_cost, get_provider, get_models

        db_models = await get_models(db)

        # Resolve org
        org = None
        if agent.org_id:
            org_result = await db.execute(
                select(Organization).where(Organization.id == agent.org_id, Organization.is_active == True)  # noqa: E712
            )
            org = org_result.scalar_one_or_none()

        effective_tier = org.tier if org else user.tier

        # Preload all BYOK keys for this user (avoids per-provider queries in the loop)
        user_api_key: str | None = None
        byok_keys_by_provider: dict[str, str] = {}
        byok_key_rows = await db.execute(
            select(UserApiKey).where(
                UserApiKey.user_id == user.id,
                UserApiKey.is_active == True,  # noqa: E712
            )
        )
        for byok_key in byok_key_rows.scalars().all():
            try:
                byok_keys_by_provider[byok_key.provider] = await decrypt_api_key_async(byok_key.encrypted_key)
            except Exception:
                logger.warning("ab_test_decrypt_error test=%s provider=%s", test_id, byok_key.provider, exc_info=True)
        # Pick a default key (first available from preferred providers)
        for _prov in ("openai", "anthropic", "google"):
            if _prov in byok_keys_by_provider:
                user_api_key = byok_keys_by_provider[_prov]
                break

        # Load ABTestRun rows (created at test creation time in the API)
        runs_result = await db.execute(
            select(ABTestRun)
            .where(ABTestRun.test_id == test_id)
            .order_by(ABTestRun.task_index, ABTestRun.variant_id)
        )
        ab_runs = runs_result.scalars().all()

        if not ab_runs:
            test.status = ABTestStatus.FAILED
            test.error_message = "No task runs found — test was not properly initialized"
            await db.commit()
            return

        # Group runs by (task_index, variant_id) for sequential execution
        completed = 0
        total_errors = 0
        consecutive_errors = 0
        last_error_message: str | None = None
        MAX_CONSECUTIVE_ERRORS = 3

        _cancel_check_interval = 5  # Check for cancellation every N runs
        # Stop before the Celery hard limit (2700s) so a large test finalizes
        # gracefully (partial) instead of being force-killed and left stuck.
        _ab_loop_start = _now_ms()
        _AB_WALL_BUDGET_MS = 2_100_000  # 35 min

        async def noop_emit(event: str, data: dict) -> None:
            pass

        for ab_run in ab_runs:
            # Resume-safe: a prior attempt (Celery retry after a transient error)
            # may have already executed this run. Each retry mints a fresh run_id,
            # so the credit_transactions.reference_id UNIQUE guard does NOT dedupe
            # — without this skip the completed run would be re-executed and the
            # user re-charged. A processed placeholder has a non-null status.
            if ab_run.status is not None:
                completed += 1
                continue
            # Check if test was cancelled (every N runs to avoid N+1 queries)
            if completed % _cancel_check_interval == 0:
                await db.refresh(test)
            if test.status == ABTestStatus.CANCELLED:
                logger.info("ab_test_cancelled test=%s after %d runs", test_id, completed)
                return
            if _now_ms() - _ab_loop_start > _AB_WALL_BUDGET_MS:
                logger.warning("ab_test_wall_budget test=%s completed=%d/%d", test_id, completed, len(ab_runs))
                break

            # Abort early if too many consecutive errors (e.g. API key invalid, credits exhausted)
            if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                test.status = ABTestStatus.FAILED
                test.error_message = "Stopped after %d consecutive failures: %s" % (
                    consecutive_errors, last_error_message or "unknown error"
                )
                test.completed_at = func.now()
                await db.commit()
                await ab_publish("test_failed", {
                    "status": "failed",
                    "error_message": test.error_message,
                    "completed_runs": completed,
                    "total_runs": test.total_runs,
                })
                await ab_publish("done", {"status": "failed", "result": test.error_message or ""})
                logger.warning("ab_test_aborted test=%s consecutive_errors=%d", test_id, consecutive_errors)
                break

            # Find the variant for this run
            variant = next((v for v in variants if v.id == ab_run.variant_id), None)
            if not variant:
                ab_run.status = "error"
                completed += 1
                test.completed_runs = completed
                await db.commit()
                continue

            # Create a real Run for this task+variant
            run_model = variant.model or agent.model_preference
            try:
                model = select_model(effective_tier, run_model, ab_run.task_text, db_models=db_models)
            except Exception:
                logger.warning("ab_test_model_select_fallback test=%s model=%s", test_id, run_model, exc_info=True)
                model = run_model or "claude-haiku-4-5-20251001"

            # Attach files for this task (shared across all variants)
            task_files = None
            if test.task_attachments:
                task_files = test.task_attachments.get(str(ab_run.task_index))

            run_id = str(uuid.uuid4())
            run = Run(
                id=run_id,
                agent_id=agent.id,
                user_id=user.id,
                task=ab_run.task_text,
                status=RunStatus.PENDING,
                attachments=task_files,
            )
            db.add(run)
            await db.commit()

            ab_run.run_id = run_id

            # Pre-bind everything the except/finally blocks touch, so a failure in
            # model/provider resolution below can't raise a NameError out of the
            # handler and leave the whole ABTest stuck RUNNING.
            credit_cost = 0
            variant_api_key = None
            ab_credit_txn = None
            start_ms = _now_ms()
            original_prompt = agent.system_prompt
            original_model = agent.model_preference

            # Execute the run inline (not via Celery — we need sequential)
            try:
                # Apply variant overrides onto the shared agent object
                # (restored in `finally`).
                if variant.system_prompt is not None:
                    agent.system_prompt = variant.system_prompt
                if variant.model:
                    agent.model_preference = variant.model

                # Resolve model + provider for this variant
                model = select_model(effective_tier, agent.model_preference, ab_run.task_text, db_models=db_models)
                provider = get_provider(model)
                credit_cost = get_credit_cost(model, db_models=db_models)

                # Resolve BYOK for this provider (from preloaded keys)
                variant_api_key = byok_keys_by_provider.get(provider)

                # Reserve credits (skip if BYOK)
                ab_credit_txn = None
                if not variant_api_key:
                    if org:
                        reserve_result = await db.execute(
                            update(Organization)
                            .where(Organization.id == org.id, Organization.credits >= credit_cost)
                            .values(credits=Organization.credits - credit_cost)
                            .returning(Organization.credits)
                        )
                        row = reserve_result.fetchone()
                    else:
                        reserve_result = await db.execute(
                            update(User)
                            .where(User.id == user.id, User.credits >= credit_cost)
                            .values(credits=User.credits - credit_cost)
                            .returning(User.credits)
                        )
                        row = reserve_result.fetchone()

                    if row is None:
                        ab_run.status = "error"
                        run.status = RunStatus.ERROR
                        run.error_message = "Insufficient credits"
                        run.completed_at = datetime.now(timezone.utc)
                        completed += 1
                        total_errors += 1
                        consecutive_errors += 1
                        last_error_message = "Insufficient credits"
                        test.completed_runs = completed
                        agent.system_prompt = original_prompt
                        agent.model_preference = original_model
                        await db.commit()
                        continue

                    ab_credit_txn = CreditTransaction(
                        user_id=user.id,
                        org_id=org.id if org else None,
                        type="reservation",
                        amount=-credit_cost,
                        balance_after=row[0],
                        description=f"A/B test run: {agent.name} ({model})",
                        run_id=run_id,
                        reference_id=run_id,
                    )
                    db.add(ab_credit_txn)

                # Execute engine
                run.status = RunStatus.RUNNING
                run.started_at = datetime.now(timezone.utc)
                run.timeout_at = datetime.now(timezone.utc) + timedelta(seconds=ENGINE_TIMEOUT)
                await db.commit()

                start_ms = _now_ms()
                engine = AgentEngine()

                engine_result = await engine.run(
                    agent=agent,
                    run=run,
                    user_tier=effective_tier,
                    db=db,
                    emit=noop_emit,
                    user_api_key=variant_api_key,
                )

                run.status = RunStatus.SUCCESS
                run.result = engine_result.result
                run.steps = engine_result.steps
                run.sources = engine_result.sources or None
                run.retrieval_usage = engine_result.retrieval_usage
                run.output = engine_result.output
                run.total_tokens = engine_result.total_tokens
                run.total_cost = engine_result.total_cost
                run.credits_used = (0 if variant_api_key else credit_cost) + _tool_credits(engine_result.steps)
                run.model_used = engine_result.model_used
                run.duration_ms = _now_ms() - start_ms
                run.completed_at = datetime.now(timezone.utc)

                # Record scores on AB test run
                consecutive_errors = 0
                ab_run.status = "success"
                ab_run.total_cost = engine_result.total_cost
                ab_run.total_tokens = engine_result.total_tokens
                ab_run.duration_ms = run.duration_ms
                ab_run.output_length = len(engine_result.result) if engine_result.result else 0

                # Confirm credit reservation on success
                if ab_credit_txn:
                    ab_credit_txn.type = "deduction"
                    ab_credit_txn.description = f"A/B test run (confirmed): {agent.name} ({model})"

            except TimeoutError:
                run.status = RunStatus.TIMEOUT
                run.error_message = "Task exceeded time limit"
                run.duration_ms = _now_ms() - start_ms
                run.completed_at = datetime.now(timezone.utc)
                ab_run.status = "timeout"
                ab_run.duration_ms = run.duration_ms
                total_errors += 1
                consecutive_errors += 1
                last_error_message = "Task exceeded time limit"
                await _release_credits(db, ab_credit_txn, user, org, credit_cost, run_id)

            except Exception as exc:
                logger.error("ab_test_run_error test=%s run=%s", test_id, run_id, exc_info=True)
                run.status = RunStatus.ERROR
                run.error_message = sanitize_error(exc, is_byok=bool(variant_api_key))[:500]
                run.duration_ms = _now_ms() - start_ms
                run.completed_at = datetime.now(timezone.utc)
                ab_run.status = "error"
                ab_run.duration_ms = run.duration_ms
                total_errors += 1
                consecutive_errors += 1
                last_error_message = run.error_message
                await _release_credits(db, ab_credit_txn, user, org, credit_cost, run_id)

            finally:
                # Restore agent state
                agent.system_prompt = original_prompt
                agent.model_preference = original_model

            completed += 1
            test.completed_runs = completed
            await db.commit()

            # Publish run result to WebSocket
            await ab_publish("run_completed", {
                "run_id": ab_run.id,
                "variant_id": ab_run.variant_id,
                "task_index": ab_run.task_index,
                "status": ab_run.status,
                "total_cost": ab_run.total_cost,
                "total_tokens": ab_run.total_tokens,
                "duration_ms": ab_run.duration_ms,
                "output_length": ab_run.output_length,
                "completed_runs": completed,
                "total_runs": test.total_runs,
            })

            logger.info(
                "ab_test_run_done test=%s variant=%s task=%d status=%s (%d/%d)",
                test_id, variant.name[:80].replace("\n", " "), ab_run.task_index, ab_run.status, completed, test.total_runs,
            )

        # Compute aggregated scores per variant (even if aborted early)
        for variant in variants:
            variant_runs = [r for r in ab_runs if r.variant_id == variant.id and r.status is not None]
            success_runs = [r for r in variant_runs if r.status == "success"]
            variant.total_runs = len(variant_runs)
            variant.success_rate = (len(success_runs) / len(variant_runs) * 100) if variant_runs else 0

            if success_runs:
                variant.avg_cost = sum(r.total_cost or 0 for r in success_runs) / len(success_runs)
                variant.avg_tokens = sum(r.total_tokens or 0 for r in success_runs) / len(success_runs)
                variant.avg_duration_ms = sum(r.duration_ms or 0 for r in success_runs) / len(success_runs)
                variant.avg_output_length = sum(r.output_length or 0 for r in success_runs) / len(success_runs)

        aborted = consecutive_errors >= MAX_CONSECUTIVE_ERRORS

        # Set final status (skip if already set to FAILED by abort logic)
        if test.status != ABTestStatus.FAILED:
            if total_errors == completed and completed > 0:
                test.status = ABTestStatus.FAILED
                test.error_message = "All runs failed: %s" % (last_error_message or "unknown error")
            else:
                test.status = ABTestStatus.COMPLETED
            test.completed_at = func.now()
        await db.commit()

        # Publish final WebSocket event (only if not already sent by abort logic)
        if not aborted:
            final_event = "test_failed" if test.status == ABTestStatus.FAILED else "test_completed"
            await ab_publish(final_event, {
                "status": test.status,
                "error_message": test.error_message,
                "completed_runs": completed,
                "total_runs": test.total_runs,
            })
            await ab_publish("done", {"status": test.status, "result": test.error_message or ""})

        # Send notification
        if aborted or test.status == ABTestStatus.FAILED:
            event = "ab_test_failed"
            title = "A/B test failed"
            body = "Your A/B test '%s' failed: %s" % (
                html_escape(test.name[:100]),
                html_escape((test.error_message or "unknown error")[:200]),
            )
        else:
            event = "ab_test_complete"
            title = "A/B test completed"
            body = "Your A/B test '%s' has finished with %d/%d successful runs." % (
                html_escape(test.name[:100]), completed - total_errors, completed,
            )

        db.add(Notification(
            user_id=user.id,
            agent_id=agent.id,
            event=event,
            title=title,
            body=body,
        ))
        await db.commit()

        logger.info(
            "ab_test_done test=%s status=%s variants=%d tasks=%d completed=%d errors=%d",
            test_id, test.status, len(variants), test.task_count, completed, total_errors,
        )


# ── Eval Harness ─────────────────────────────────────────────


@celery_app.task(
    name="run_eval",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 2},
    # Eval is an explicit batch job (up to 50 cases run sequentially), so it gets
    # a longer ceiling than the default 600s/660s. Retries are disabled-in-effect
    # by the idempotency guard (a RUNNING→terminal run won't re-execute).
    soft_time_limit=3000,
    time_limit=3300,
)
def run_eval_task(self, eval_run_id: str) -> None:
    run_async(_run_eval(eval_run_id))


async def _run_eval(eval_run_id: str) -> None:
    from app.core.engine import AgentEngine, TIMEOUT_SECONDS as ENGINE_TIMEOUT
    from app.core import eval_scoring
    from app.core.llm_router import select_model, get_credit_cost, get_provider, get_models
    from app.models.eval import EvalSuite, EvalRun, EvalCaseResult, EvalStatus

    redis_conn = await _get_redis()
    channel = f"eval_run:{eval_run_id}"

    async def emit(event: str, data: dict) -> None:
        await _publish(redis_conn, channel, event, data)

    async def noop_emit(event: str, data: dict) -> None:
        return None

    async with _get_session_factory()() as db:
        row = (
            await db.execute(
                select(EvalRun, EvalSuite, Agent, User)
                .outerjoin(EvalSuite, EvalRun.suite_id == EvalSuite.id)
                .outerjoin(Agent, EvalRun.agent_id == Agent.id)
                .outerjoin(User, EvalRun.user_id == User.id)
                .where(EvalRun.id == eval_run_id)
            )
        ).one_or_none()
        if not row:
            return
        eval_run, suite, agent, user = row
        if eval_run.status in EvalStatus.TERMINAL:
            return  # idempotency on retry
        if not suite or not agent or not user:
            eval_run.status = EvalStatus.FAILED
            eval_run.error_message = "Suite, agent, or user not found"
            eval_run.completed_at = datetime.now(timezone.utc)
            await db.commit()
            return

        cases = list(suite.cases or [])
        eval_run.status = EvalStatus.RUNNING
        eval_run.total_cases = len(cases)
        eval_run.started_at = datetime.now(timezone.utc)
        await db.commit()
        await emit("status_change", {"status": "running", "total_cases": len(cases)})

        db_models = await get_models(db)

        org = None
        if agent.org_id:
            org = (
                await db.execute(
                    select(Organization).where(Organization.id == agent.org_id, Organization.is_active == True)  # noqa: E712
                )
            ).scalar_one_or_none()
        effective_tier = org.tier if org else user.tier

        byok_by_provider: dict[str, str] = {}
        for k in (
            await db.execute(
                select(UserApiKey).where(UserApiKey.user_id == user.id, UserApiKey.is_active == True)  # noqa: E712
            )
        ).scalars().all():
            try:
                byok_by_provider[k.provider] = await decrypt_api_key_async(k.encrypted_key)
            except Exception:
                logger.warning("eval_decrypt_error run=%s provider=%s", eval_run_id, k.provider)

        # One judge for the whole run, on a provider the agent already reaches.
        judge_model = eval_scoring.pick_judge_model(
            select_model(effective_tier, agent.model_preference, suite.name, db_models=db_models), db_models,
        )
        judge_api_key = byok_by_provider.get(get_provider(judge_model, db_models))

        passed = failed = total_errors = total_credits = 0
        total_cost = 0.0
        score_sum = 0.0
        scored = 0

        # Wall-clock budget — stop gracefully (finalize what's done) before the
        # Celery hard time-limit (3300s) so a large/slow suite never ends up stuck
        # RUNNING after a hard kill. Remaining cases are simply left unrun.
        loop_start_ms = _now_ms()
        _EVAL_WALL_BUDGET_MS = 2_700_000  # 45 min

        for idx, case in enumerate(cases):
            if idx % 5 == 0:
                cur = (
                    await db.execute(select(EvalRun.status).where(EvalRun.id == eval_run_id))
                ).scalar_one_or_none()
                if cur == EvalStatus.CANCELLED:
                    break
            if _now_ms() - loop_start_ms > _EVAL_WALL_BUDGET_MS:
                logger.warning("eval_wall_budget_exceeded run=%s done=%d/%d", eval_run_id, idx, len(cases))
                break

            # Resume-safe: skip a case already scored (e.g. a transient-error retry
            # re-entered the task). Prevents duplicate results + double credit charge.
            already = (
                await db.execute(
                    select(EvalCaseResult.id).where(
                        EvalCaseResult.eval_run_id == eval_run_id, EvalCaseResult.case_index == idx
                    )
                )
            ).scalar_one_or_none()
            if already:
                continue

            input_text = str(case.get("input", ""))
            assertions = case.get("assertions", []) or []

            case_research = case.get("research") or None
            run_id = str(uuid.uuid4())
            run = Run(
                id=run_id, agent_id=agent.id, user_id=user.id, task=input_text, status=RunStatus.PENDING,
                mode="research" if case_research else "standard",
                research={"depth": case_research.get("depth", "quick"), "include_kb": True} if case_research else None,
            )
            db.add(run)
            await db.commit()

            cr = EvalCaseResult(eval_run_id=eval_run_id, case_index=idx, input=input_text, run_id=run_id)
            credit_txn = None
            # Pre-bind vars the except blocks reference, so a model/provider
            # resolution failure below can't raise a NameError out of the handler
            # and leave the EvalRun stuck RUNNING.
            credit_cost = 0
            case_api_key = None
            start_ms = _now_ms()
            try:
                model = select_model(effective_tier, agent.model_preference, input_text, db_models=db_models)
                provider = get_provider(model, db_models)
                credit_cost = get_credit_cost(model, db_models=db_models)
                if case_research:
                    from app.core import research as deep_research
                    research_depth = run.research["depth"]
                    if research_depth not in deep_research.allowed_depths(effective_tier):
                        raise RuntimeError(
                            f"Deep Research '{research_depth}' isn't available on the {effective_tier} plan"
                        )
                    credit_cost = deep_research.credit_cost(credit_cost, research_depth)
                case_api_key = byok_by_provider.get(provider)

                if not case_api_key:
                    pool = Organization if org else User
                    pool_id = org.id if org else user.id
                    reserve = await db.execute(
                        update(pool).where(pool.id == pool_id, pool.credits >= credit_cost)
                        .values(credits=pool.credits - credit_cost).returning(pool.credits)
                    )
                    bal = reserve.fetchone()
                    if bal is None:
                        cr.status = "error"
                        cr.passed = False
                        cr.score = 0.0
                        run.status = RunStatus.ERROR
                        run.error_message = "Insufficient credits"
                        run.completed_at = datetime.now(timezone.utc)
                        db.add(cr)
                        failed += 1
                        total_errors += 1
                        eval_run.completed_cases = idx + 1
                        await db.commit()
                        continue
                    credit_txn = CreditTransaction(
                        user_id=user.id, org_id=org.id if org else None, type="reservation",
                        amount=-credit_cost, balance_after=bal[0],
                        description=f"Eval run: {agent.name} ({model})", run_id=run_id, reference_id=run_id,
                    )
                    db.add(credit_txn)

                run.status = RunStatus.RUNNING
                run.started_at = datetime.now(timezone.utc)
                run.timeout_at = datetime.now(timezone.utc) + timedelta(seconds=ENGINE_TIMEOUT)
                await db.commit()

                if case_research:
                    engine_result = await deep_research.execute(
                        agent=agent, run=run, model=model, user_api_key=case_api_key, db=db,
                    )
                else:
                    engine_result = await AgentEngine().run(
                        agent=agent, run=run, user_tier=effective_tier, db=db,
                        emit=noop_emit, user_api_key=case_api_key,
                    )
                output = engine_result.result or ""
                run.status = RunStatus.SUCCESS
                run.result = output
                run.steps = engine_result.steps
                run.sources = engine_result.sources or None
                run.retrieval_usage = engine_result.retrieval_usage
                run.output = engine_result.output
                run.total_tokens = engine_result.total_tokens
                run.total_cost = engine_result.total_cost
                run.credits_used = (0 if case_api_key else credit_cost) + _tool_credits(engine_result.steps)
                run.model_used = engine_result.model_used
                run.duration_ms = _now_ms() - start_ms
                run.completed_at = datetime.now(timezone.utc)
                if credit_txn:
                    credit_txn.type = "deduction"
                total_cost += float(engine_result.total_cost or 0)
                total_credits += 0 if case_api_key else credit_cost

                # ── Score assertions ──
                details: list[dict] = []
                all_pass = True
                case_score_sum = 0.0
                first_judge_reason = None
                for a in assertions:
                    atype = a.get("type")
                    if atype == "judge":
                        p, sc, reason = await eval_scoring.judge(
                            a.get("criteria", ""), input_text, output,
                            model=judge_model, api_key=judge_api_key, fallback=(model, case_api_key),
                        )
                        details.append({"type": "judge", "passed": p, "score": round(sc, 3), "detail": reason})
                        case_score_sum += sc
                        if first_judge_reason is None:
                            first_judge_reason = reason
                    elif atype == "faithfulness":
                        evidence = ((engine_result.steps or [{}])[-1] or {}).get("evidence") or {}
                        min_score = float(a.get("value") or eval_scoring.FAITHFULNESS_DEFAULT_MIN)
                        p, sc, detail = await eval_scoring.faithfulness(
                            output, evidence, min_score=min_score, model=judge_model, api_key=judge_api_key,
                            fallback=(model, case_api_key),
                        )
                        details.append({"type": "faithfulness", "passed": p, "score": sc, "detail": detail})
                        case_score_sum += sc
                    elif atype in eval_scoring.SOURCE_ASSERTIONS:
                        p, detail = eval_scoring.evaluate_source(
                            atype, a.get("value", ""),
                            retrieved=eval_scoring.retrieved_sources(engine_result.steps),
                            cited=engine_result.sources or [],
                        )
                        details.append({"type": atype, "passed": p, "detail": detail})
                        case_score_sum += 1.0 if p else 0.0
                    else:
                        p, detail = eval_scoring.evaluate_deterministic(atype, a.get("value", ""), output)
                        details.append({"type": atype, "passed": p, "detail": detail})
                        case_score_sum += 1.0 if p else 0.0
                    if not p:
                        all_pass = False

                case_score = case_score_sum / len(assertions) if assertions else 0.0
                cr.output = output[:20000]
                cr.passed = all_pass
                cr.score = round(case_score, 3)
                cr.judge_reasoning = first_judge_reason
                cr.assertions = details
                cr.status = "success"
                cr.total_cost = float(engine_result.total_cost or 0)
                cr.duration_ms = run.duration_ms
                passed += 1 if all_pass else 0
                failed += 0 if all_pass else 1
                score_sum += case_score
                scored += 1

            except TimeoutError:
                run.status = RunStatus.TIMEOUT
                run.error_message = "Task exceeded time limit"
                run.completed_at = datetime.now(timezone.utc)
                cr.status = "timeout"
                cr.passed = False
                cr.score = 0.0
                failed += 1
                total_errors += 1
                await _release_credits(db, credit_txn, user, org, credit_cost, run_id)
            except Exception as exc:
                logger.error("eval_case_error run=%s case=%d", eval_run_id, idx, exc_info=True)
                run.status = RunStatus.ERROR
                run.error_message = sanitize_error(exc, is_byok=bool(case_api_key))[:500]
                run.completed_at = datetime.now(timezone.utc)
                cr.status = "error"
                cr.passed = False
                cr.score = 0.0
                failed += 1
                total_errors += 1
                await _release_credits(db, credit_txn, user, org, credit_cost, run_id)

            db.add(cr)
            eval_run.completed_cases = idx + 1
            await db.commit()
            await emit("case_done", {
                "case_index": idx, "passed": cr.passed, "score": cr.score,
                "status": cr.status, "completed": idx + 1, "total": len(cases),
            })

        # ── Finalize ── aggregate from persisted results so totals are correct
        # even if a transient-error retry resumed mid-run (see resume guard above).
        was_cancelled = (
            await db.execute(select(EvalRun.status).where(EvalRun.id == eval_run_id))
        ).scalar_one() == EvalStatus.CANCELLED

        result_rows = (
            await db.execute(
                select(EvalCaseResult.passed, EvalCaseResult.score, EvalCaseResult.status, EvalCaseResult.total_cost)
                .where(EvalCaseResult.eval_run_id == eval_run_id)
            )
        ).all()
        agg_passed = sum(1 for r in result_rows if r.passed)
        agg_failed = sum(1 for r in result_rows if not r.passed)
        scores = [r.score for r in result_rows if r.score is not None]
        agg_cost = sum(float(r.total_cost or 0) for r in result_rows)
        any_success = any(r.status == "success" for r in result_rows)
        # Credits actually charged to the child runs of this eval (resume-safe).
        agg_credits = (
            await db.execute(
                select(func.coalesce(func.sum(Run.credits_used), 0))
                .select_from(EvalCaseResult)
                .join(Run, EvalCaseResult.run_id == Run.id)
                .where(EvalCaseResult.eval_run_id == eval_run_id)
            )
        ).scalar() or 0

        eval_run.passed = agg_passed
        eval_run.failed = agg_failed
        eval_run.avg_score = round(sum(scores) / len(scores), 3) if scores else None
        eval_run.total_cost = round(agg_cost, 6)
        eval_run.total_credits_used = int(agg_credits)
        if was_cancelled:
            eval_run.status = EvalStatus.CANCELLED
        elif result_rows and not any_success:
            eval_run.status = EvalStatus.FAILED
            eval_run.error_message = "All cases errored"
        else:
            eval_run.status = EvalStatus.COMPLETED
        eval_run.completed_at = datetime.now(timezone.utc)
        await db.commit()

        passed, failed = agg_passed, agg_failed
        await emit("done", {"status": eval_run.status, "passed": passed, "failed": failed,
                            "avg_score": eval_run.avg_score})
        db.add(Notification(
            user_id=user.id, agent_id=agent.id,
            event="eval_complete" if eval_run.status == EvalStatus.COMPLETED else "eval_failed",
            title="Eval run finished" if eval_run.status == EvalStatus.COMPLETED else "Eval run failed",
            body="Eval '%s': %d passed / %d failed." % (html_escape(suite.name[:100]), passed, failed),
        ))
        await db.commit()
        logger.info("eval_done run=%s status=%s passed=%d failed=%d", eval_run_id, eval_run.status, passed, failed)


# ── Auto-Optimize ────────────────────────────────────────────


@celery_app.task(
    name="app.workers.tasks.optimize_agent",
    bind=True,
    # A pass replays up to ~70 tasks; runner.WALL_BUDGET_SECONDS (45 min)
    # ends it cleanly before these limits.
    soft_time_limit=3000,
    time_limit=3300,
)
def optimize_agent_task(self, optimization_id: str) -> None:
    from app.core.metrics import task_duration_seconds
    with task_duration_seconds.labels("optimize_agent").time():
        run_async(_optimize_agent(optimization_id))


async def _optimize_agent(optimization_id: str) -> None:
    from app.core.optimize import runner
    await runner.execute(optimization_id, _get_session_factory())


# ── Batch Run Processing ─────────────────────────────────────


@celery_app.task(
    name="app.workers.tasks.process_batch",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_kwargs={"max_retries": 1},
)
def process_batch_task(self, batch_id: str) -> None:
    """Process batch items sequentially, checking for cancellation periodically."""
    from app.core.metrics import task_duration_seconds
    with task_duration_seconds.labels("process_batch").time():
        run_async(_process_batch(batch_id))


async def _process_batch(batch_id: str) -> None:
    from app.models.batch_run import BatchRun, BatchRunItem, BatchRunStatus
    from app.models.run import Run, RunStatus as RS
    async with _get_session_factory()() as db:
        result = await db.execute(select(BatchRun).where(BatchRun.id == batch_id))
        batch = result.scalar_one_or_none()
        if not batch:
            return

        await db.execute(
            update(BatchRun).where(BatchRun.id == batch_id)
            .values(status=BatchRunStatus.RUNNING)
        )
        await db.commit()

        items_result = await db.execute(
            select(BatchRunItem)
            .where(BatchRunItem.batch_id == batch_id, BatchRunItem.status == "pending")
            .order_by(BatchRunItem.position)
        )
        items = items_result.scalars().all()

        for i, item in enumerate(items):
            # Check cancellation every 10 items (not every item)
            if i % 10 == 0:
                cancel_check = await db.execute(
                    select(BatchRun.status).where(BatchRun.id == batch_id)
                )
                if cancel_check.scalar() == BatchRunStatus.CANCELLED:
                    break

            try:
                run = Run(
                    agent_id=batch.agent_id,
                    user_id=batch.user_id,
                    task=item.task,
                    status=RS.PENDING,
                )
                db.add(run)
                await db.flush()

                item.run_id = run.id
                item.status = "running"
                await db.commit()

                await asyncio.to_thread(run_agent_task.delay, run.id)

                # REL-5: previous code did a busy poll (2s × 90 iterations =
                # 3min worker hold per item). For a 100-item batch that was
                # 5 hours of worker time wasted on sleep. We now subscribe to
                # the run's Redis channel and wake on the "done" event; the
                # 180s timeout still bounds wait if pubsub is missed.
                ps_redis = await _get_redis()
                channel_name = f"run:{run.id}"
                got_done = False
                try:
                    async with ps_redis.pubsub() as ps:
                        await ps.subscribe(channel_name)
                        try:
                            async with asyncio.timeout(TIMEOUT_SECONDS + 30):
                                async for message in ps.listen():
                                    if message.get("type") != "message":
                                        continue
                                    try:
                                        payload = json.loads(message["data"])
                                    except Exception:
                                        continue
                                    if payload.get("event") == "done":
                                        got_done = True
                                        break
                        except TimeoutError:
                            pass
                except Exception:
                    logger.warning("batch_pubsub_wait_failed run=%s", run.id, exc_info=True)

                await db.refresh(run)
                if not got_done and run.status not in RS.TERMINAL:
                    # Fallback brief poll in case pubsub was unreliable
                    for _ in range(5):
                        await asyncio.sleep(2)
                        await db.refresh(run)
                        if run.status in RS.TERMINAL:
                            break

                if run.status == RS.SUCCESS:
                    item.status = "success"
                    await db.execute(
                        update(BatchRun).where(BatchRun.id == batch_id)
                        .values(completed_count=BatchRun.completed_count + 1)
                    )
                else:
                    item.status = "error" if run.status == RS.ERROR else "timeout"
                    item.error = run.error_message[:500] if run.error_message else "Run did not complete"
                    await db.execute(
                        update(BatchRun).where(BatchRun.id == batch_id)
                        .values(failed_count=BatchRun.failed_count + 1)
                    )

                await db.commit()

            except Exception as e:
                item.status = "error"
                item.error = "Internal processing error"
                await db.execute(
                    update(BatchRun).where(BatchRun.id == batch_id)
                    .values(failed_count=BatchRun.failed_count + 1)
                )
                await db.commit()
                logger.warning("batch_item_error batch=%s item=%s", batch_id, item.id, exc_info=True)

        # Finalize
        final_check = await db.execute(
            select(BatchRun.status).where(BatchRun.id == batch_id)
        )
        final_status = final_check.scalar()
        new_status = final_status if final_status == BatchRunStatus.CANCELLED else BatchRunStatus.COMPLETED

        await db.execute(
            update(BatchRun).where(BatchRun.id == batch_id)
            .values(status=new_status, completed_at=datetime.now(timezone.utc))
        )
        await db.commit()
        logger.info("batch_done batch=%s status=%s", batch_id, new_status)


# ── Chat Mode ─────────────────────────────────────────────────


async def _finalize_chat_message(
    db: AsyncSession, message_id: str, run: Run, *, cost: Decimal | None = None,
) -> None:
    """Copy Run outcome into the linked ChatMessage and bump session rollups.
    *cost* replaces the run's own cost (see _finish_run).

    Called from _execute_inner inside the same transaction as the Run update,
    so either both succeed or both roll back.
    """
    from app.models.chat import ChatMessage, ChatSession

    msg_result = await db.execute(select(ChatMessage).where(ChatMessage.id == message_id))
    msg = msg_result.scalar_one_or_none()
    if not msg:
        logger.warning("chat_message_missing message_id=%s run=%s", message_id, run.id)
        return

    if run.status == RunStatus.SUCCESS:
        msg.content = run.result or ""
        msg.sources = run.sources
        # Files the agent produced (images, audio, documents) belong to its
        # reply; the user's own uploads stay on their message.
        generated = [a for a in (run.attachments or []) if a.get("source") == "tool"]
        msg.attachments = generated or None
        msg.error = None
    else:
        msg.content = ""
        msg.error = (run.error_message or str(run.status))[:500]

    # Engine returns total_cost as float; DECIMAL column expects Decimal for arithmetic
    msg_tokens = int(run.total_tokens or 0)
    msg_cost = cost if cost is not None else Decimal(str(run.total_cost or 0))
    msg.tokens = msg_tokens
    msg.cost = msg_cost

    # Session rollup — use an atomic SQL increment, not Python read-modify-write,
    # so two concurrent assistant turns on the same session can't lose an
    # increment. See PRODUCTION_AUDIT REL-4.
    await db.execute(
        update(ChatSession)
        .where(ChatSession.id == msg.session_id)
        .values(
            message_count=ChatSession.message_count + 1,
            total_tokens=ChatSession.total_tokens + msg_tokens,
            total_cost=ChatSession.total_cost + msg_cost,
            last_message_at=datetime.now(timezone.utc),
        )
    )


async def _artifact_notes(db: AsyncSession, run_ids: list[str]) -> dict[str, str]:
    """{run_id: note} listing the artifacts each run made (latest version)."""
    from app.models.artifact import Artifact

    if not run_ids:
        return {}
    rows = (await db.execute(
        select(Artifact.run_id, Artifact.root_id, Artifact.type, Artifact.title, Artifact.version)
        .where(Artifact.run_id.in_(run_ids))
        .order_by(Artifact.created_at)
    )).all()
    latest: dict[str, dict[str, str]] = {}
    for run_id, root_id, kind, title, version in rows:
        latest.setdefault(run_id, {})[root_id] = f"{kind} '{title}' (artifact_id: {root_id}, version {version})"
    return {
        run_id: "\n\n[Already shown with this answer: " + "; ".join(items.values()) + "]"
        for run_id, items in latest.items()
    }


async def _build_chat_history(db: AsyncSession, session_id: str, before_sequence: int) -> list[dict]:
    """Build engine-ready history of PRIOR finalised turns, oldest first.

    Excludes the current user message (its content + attachments are passed
    separately as run.task / run.attachments and re-injected by the engine).
    Including it here would duplicate the user turn — and for image uploads
    the duplicate text-only copy causes vision models to respond as if no
    image was attached, since the latter occurrence is the only one with
    the actual image block.

    Prior user turns that carried images get those images re-attached so the
    model "remembers" them across the conversation. Only the most recent image
    turns are replayed (see engine `_CHAT_HISTORY_*` constants); older image
    turns degrade to a text note naming the omitted files to bound token cost.
    """
    from app.models.chat import ChatMessage, ChatMessageRole
    from app.core.engine import (
        _CHAT_HISTORY_IMAGE_TURNS,
        _CHAT_HISTORY_MAX_IMAGES,
        build_history_image_blocks,
        image_attachment_names,
    )

    # Load only the most recent slice rather than the whole session — the engine
    # truncates history to _CHAT_MAX_HISTORY_TOKENS (30k) and replays at most the
    # last few image turns, so older messages are discarded anyway. Without this
    # cap a long-lived session loads thousands of rows into memory every turn.
    # Uses the (session_id, sequence) index; fetched DESC then reversed to ASC.
    _MAX_HISTORY_MESSAGES = 500
    result = await db.execute(
        select(ChatMessage)
        .where(
            ChatMessage.session_id == session_id,
            ChatMessage.sequence < before_sequence,
        )
        .order_by(ChatMessage.sequence.desc())
        .limit(_MAX_HISTORY_MESSAGES)
    )
    rows = list(reversed(result.scalars().all()))

    # Indices of prior user turns that carried images; replay only the most
    # recent few to keep the context window bounded.
    image_turn_idx = [
        i for i, r in enumerate(rows)
        if r.role == ChatMessageRole.USER and image_attachment_names(r.attachments)
    ]
    replay_idx = set(image_turn_idx[-_CHAT_HISTORY_IMAGE_TURNS:])

    # Artifacts an earlier turn made are named in that turn's answer, so a
    # follow-up ("make it a bar chart") can update the right one.
    artifact_notes = await _artifact_notes(db, [r.run_id for r in rows if r.run_id])

    history: list[dict] = []
    remaining_images = _CHAT_HISTORY_MAX_IMAGES
    for i, r in enumerate(rows):
        if not r.content:
            continue
        if r.run_id in artifact_notes:
            history.append({"role": r.role, "content": r.content + artifact_notes[r.run_id]})
            continue
        names = image_attachment_names(r.attachments) if r.role == ChatMessageRole.USER else []
        if names and i in replay_idx and remaining_images > 0:
            blocks = await build_history_image_blocks(r.attachments, remaining_images)
            if blocks:
                remaining_images -= len(blocks)
                history.append(
                    {"role": r.role, "content": [{"type": "text", "text": r.content}, *blocks]}
                )
                continue
        if names:
            # Image existed but isn't replayed (older turn, cap reached, or the
            # file was unreadable) — leave a breadcrumb so the model has context.
            note = (
                f"\n[Image attachment(s) from this earlier turn omitted from "
                f"context: {', '.join(names)}]"
            )
            history.append({"role": r.role, "content": r.content + note})
            continue
        history.append({"role": r.role, "content": r.content})
    return history


@celery_app.task(
    name="run_chat_message",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    # Same headroom as run_agent: a chat turn can be a Deep Research run
    # (up to RESEARCH_MAX_SECONDS) — the global 600s limit would kill it.
    soft_time_limit=3300,
    time_limit=3540,
)
def run_chat_message_task(self, message_id: str) -> None:
    """Execute the assistant turn for a ChatMessage placeholder.

    Reads the linked Run + prior chat history, calls the engine with history,
    and back-fills the ChatMessage on completion (handled by _execute_inner).
    """
    from app.core.engine import truncate_chat_history
    from app.core.metrics import task_duration_seconds

    async def _run() -> None:
        from app.models.chat import ChatMessage

        async with _get_session_factory()() as db:
            msg_result = await db.execute(
                select(ChatMessage).where(ChatMessage.id == message_id)
            )
            msg = msg_result.scalar_one_or_none()
            if not msg or not msg.run_id:
                logger.warning("chat_message_missing_or_no_run message=%s", message_id)
                return
            # The placeholder is created with the run: TTFT counts from there.
            run_timing.start(SimpleNamespace(id=msg.run_id, created_at=msg.created_at))
            # `msg` is the assistant placeholder at sequence N+1; the user
            # message we're answering is at N. Exclude both — the user turn
            # is delivered through run.task / run.attachments by the engine.
            with run_timing.phase("chat_history"):
                history_raw = await _build_chat_history(db, msg.session_id, msg.sequence - 1)

        history = truncate_chat_history(history_raw)
        await _execute(msg.run_id, history=history, chat_message_id=message_id, allow_suspend=True)

    with task_duration_seconds.labels("run_chat_message").time():
        run_async(_run())
