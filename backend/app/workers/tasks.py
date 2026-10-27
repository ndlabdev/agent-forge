import asyncio
from typing import Any
import contextvars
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
from app.core import guardrails, run_cancel, run_events, run_timing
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
from app.models.run import MAX_WAITING_PER_AGENT, Run, RunStatus
from app.schemas.pipeline import has_approval_step
from app.models.user import User
from app.models.usage_alert import UsageAlert
from app.models.user_api_key import UserApiKey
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
    try:
        await _execute_inner(
            run_id, redis_conn, history=history, chat_message_id=chat_message_id,
            allow_suspend=allow_suspend, resume=resume,
        )
    finally:
        await _after_run(run_id)


async def _after_run(run_id: str) -> None:
    """A run that belongs to a batch, an eval or a schedule tells it it has
    ended (one lookup by id for any other run). Best-effort: their sweeps
    cover a miss."""
    try:
        from app.workers import batch_runner
        await batch_runner.on_run_ended(run_id)
    except Exception:
        logger.warning("batch_hook_failed run=%s", run_id, exc_info=True)
    try:
        from app.workers import eval_runner
        await eval_runner.on_run_ended(run_id)
    except Exception:
        logger.warning("eval_hook_failed run=%s", run_id, exc_info=True)
    try:
        from app.workers import schedule_runner
        await schedule_runner.on_run_ended(run_id)
    except Exception:
        logger.warning("schedule_hook_failed run=%s", run_id, exc_info=True)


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
        (the steps of a multi-step agent, delegation children) await the result inline.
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
        # keys / JSONB references (another agent's steps, schedules) don't dangle. Refuse
        # to execute a deleted agent here — this is the shared chokepoint for every
        # path (direct run, a step's run, re-run), so it stays consistent with
        # get_owned_agent, the delegate tool, and the schedule processor, which all
        # treat is_active=False as unavailable. No credits are reserved yet, so this
        # is a clean failure; in a multi-step run it surfaces as "Step N failed: ...".
        if not agent.is_active:
            await _fail_run(db, run, "AGENT_DELETED", "This agent has been deleted and can no longer run", paused=resume)
            await emit("done", {"status": "error", "result": "AGENT_DELETED: This agent has been deleted"})
            return
        # A run queued before the owner was deactivated/banned must not execute.
        if not user.is_active:
            await _fail_run(db, run, "USER_INACTIVE", "This account is inactive", paused=resume)
            await emit("done", {"status": "error", "result": "USER_INACTIVE: This account is inactive"})
            return

        # An agent that stops to ask a person: only so many of its runs may be
        # waiting at once. (Checked here — every way a run starts comes through.)
        if not resume and run.status == RunStatus.PENDING and (
            (agent.approval_config or {}).get("enabled") or has_approval_step(agent.pipeline)
        ):
            waiting = (await db.execute(
                select(func.count()).select_from(Run).where(
                    Run.agent_id == agent.id, Run.status == RunStatus.WAITING_APPROVAL)
            )).scalar_one()
            if waiting >= MAX_WAITING_PER_AGENT:
                await _fail_run(
                    db, run, "TOO_MANY_WAITING",
                    f"{waiting} runs of this agent are already waiting for approval. Decide some of them first.",
                    paused=False)
                await emit("done", {"status": "error", "result": "TOO_MANY_WAITING"})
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
                run.id, redis_conn, chat_message_id=chat_message_id,
                # An eval, or a website visitor, runs unattended: an approval
                # step ends its run instead of waiting.
                allow_suspend=allow_suspend and run.origin not in (EVAL_ORIGIN, WIDGET_ORIGIN),
            )
            return

        # A case of an eval of unsaved settings: this run uses them, on a copy
        # of the agent that is never written (only the eval's own case runs —
        # not the runs they make, which run other agents).
        if run.origin == EVAL_ORIGIN and run.parent_run_id is None and not resume:
            from app.workers import eval_runner
            draft = await eval_runner.draft_of(db, run.id)
            if draft:
                eval_runner.apply_draft(db, agent, draft)

        # Its Prompt Library prompt, when it has one: checked on every run, and
        # the run stops with the reason rather than run other instructions
        # (services/prompt_resolver). Not for Deep Research (it doesn't use the
        # agent's instructions) nor a resumed run (they're in its snapshot).
        instructions: str | None = None
        if not resume and run.mode != "research":
            from app.services import prompt_resolver
            try:
                resolved = await prompt_resolver.for_agent(db, agent)
            except prompt_resolver.PromptUnavailable as exc:
                await _prompt_unavailable(db, run, agent, exc)
                await emit("done", {"status": "error", "result": f"PROMPT_UNAVAILABLE: {exc.message}"})
                return
            if resolved is not None:
                instructions = resolved.text
                run.prompt_template_id, run.prompt_version = resolved.template_id, resolved.version

        # A website visitor's run (or one made under it): the tools it may have.
        tool_allowlist = None
        if run.origin == WIDGET_ORIGIN:
            from app.core.widgets import visitor_tool_allowlist
            tool_allowlist = await visitor_tool_allowlist(db, run, agent)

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
                    # Nobody is there to approve a visitor's request (and its
                    # tools needing approval were removed): never pauses.
                    allow_suspend=allow_suspend and run.origin != WIDGET_ORIGIN,
                    resume_state=run.resume_state if resume else None,
                    approval_decision=decision if resume else None,
                    # A run made by an eval (or under one): tools with side
                    # effects return a stub, nothing waits for approval.
                    dry_run_tools=run.origin == EVAL_ORIGIN,
                    tool_allowlist=tool_allowlist,
                    instructions=instructions,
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

            # Confirm credit reservation on success
            if credit_txn:
                credit_txn.type = "deduction"
                credit_txn.description = f"Agent run (confirmed): {agent.name} ({model})"

            done_event = {"status": "success", "result": engine_result.result}
            logger.info("run_completed run=%s status=success tokens=%d cost=%.6f duration=%dms", run.id, engine_result.total_tokens, engine_result.total_cost, run.duration_ms)

        except EngineSuspended as exc:
            suspended = exc
            from app.core.agent_access import approval_for_managers
            for_managers = await approval_for_managers(db, run.user_id, agent)
            approval_notification = _suspend_run(
                db, run, agent, exc, byok=bool(user_api_key), for_managers=for_managers)

        except run_cancel.RunCancelled as exc:
            # Stopped by a person between two steps. Once it has called the
            # model it is charged as a finished run is (what it streamed was
            # work done); stopped before its first step, it costs nothing.
            run.status = RunStatus.CANCELLED
            run.resume_state = None
            run.error_message = "Stopped"
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)
            agent_stats_success = None
            if exc.worked:
                run.credits_used = 0 if user_api_key else credit_cost
                if credit_txn:
                    credit_txn.type = "deduction"
                    credit_txn.description = f"Agent run (stopped): {agent.name} ({model})"
            else:
                await _release_credits(db, credit_txn, user, org, credit_cost, run.id)
            done_event = {"status": "cancelled", "result": "Stopped"}
            logger.info("run_cancelled run=%s worked=%s duration=%dms", run.id, exc.worked, run.duration_ms)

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
            if for_managers:
                await _notify_managers(db, run, agent, approval_id=ap["id"], tool_name=ap["tool_name"])
            else:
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


# Set while an eval runs its cases: those runs are measurements, not work the
# owner asked for — they don't count in the agent's statistics, notify, or call
# webhooks. (Runs started inside the same task, such as a step's run, inherit it.)
# Runs made by an eval, and the runs made under them (steps, delegation):
# tools run as dry runs (tools/dry_run.py). Children inherit it (inherit_origin).
EVAL_ORIGIN = "eval"
# A website visitor's run through an agent's widget (core/widgets.py): its tools
# are limited. Children inherit it, so a step's or a delegated run is too.
WIDGET_ORIGIN = "widget"


def inherit_origin(parent_origin: str | None) -> str | None:
    """What a child run's origin is: an eval's stays an eval's, a widget's stays
    a widget's (both limit what the run may do); other origins (MCP, A2A, a
    webhook) name where a conversation started and stay on the top run."""
    return parent_origin if parent_origin in (EVAL_ORIGIN, WIDGET_ORIGIN) else None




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
    for_managers: bool = False,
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
    if for_managers:
        notification = Notification(
            user_id=run.user_id, agent_id=agent.id, run_id=run.id, event="approval_waiting",
            title=f"Waiting for approval: {ap['tool_name']}",
            body=f"'{agent.name}' wants to call '{ap['tool_name']}'. Its managers decide; the run goes on once they do.")
    else:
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
        # created by the deep_research tool, steps of multi-step agents and evals.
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

    # Mark run as running — commit credit reservation + status together. Only
    # one still to run: stopped while it was set up (POST /runs/{id}/cancel),
    # the reservation is rolled back with it and it doesn't start.
    now = datetime.now(timezone.utc)
    started = (await db.execute(
        update(Run).where(Run.id == run.id, Run.status.in_(RunStatus.IN_PROGRESS))
        .values(status=RunStatus.RUNNING, started_at=now, timeout_at=now + timedelta(seconds=TIMEOUT_SECONDS))
        .returning(Run.id)
    )).first()
    if started is None:
        run_id = run.id
        await db.rollback()
        logger.info("execute_skipped run=%s reason=stopped_before_start", run_id)
        return None
    run.status, run.started_at, run.timeout_at = RunStatus.RUNNING, now, now + timedelta(seconds=TIMEOUT_SECONDS)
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
        async with _get_session_factory()() as stats_db:
            await _update_agent_stats(stats_db, agent_id, success)
            await stats_db.commit()
    except Exception:
        logger.warning("agent_stats_update_failed agent=%s", agent_id, exc_info=True)


async def _prompt_unavailable(db: AsyncSession, run: Run, agent: Agent, exc) -> None:
    """Fail *run*: its agent's Prompt Library prompt can't be used. Who manages
    the agent hears of it — once a day per agent, however many runs fail."""
    from datetime import timedelta
    from html import escape

    from app.core.agent_access import managers_of
    logger.warning("prompt_unavailable run=%s agent=%s reason=%s", run.id, agent.id, exc.reason)
    told = (await db.execute(select(Notification.id).where(
        Notification.agent_id == agent.id, Notification.event == "prompt_unavailable",
        Notification.created_at > datetime.now(timezone.utc) - timedelta(days=1)).limit(1))).scalar_one_or_none()
    if told is None:
        for user_id in await managers_of(db, agent):
            db.add(Notification(
                user_id=user_id, agent_id=agent.id, run_id=run.id, event="prompt_unavailable",
                title=f"{escape(agent.name[:80])} can't run: its prompt isn't available"[:200],
                body=(f"{escape(exc.message)}. Its runs stop until you link another prompt or detach it "
                      "(the agent's Config tab).")[:500]))
    await _fail(db, run, "PROMPT_UNAVAILABLE", exc.message)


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

        # No settings row = the defaults: failures and time-outs, in-app only
        # (docs/AGENTS_UI_PLAN.md §9, Q7).
        from app.models.notification_setting import DEFAULTS
        if not (getattr(setting, event_field) if setting else DEFAULTS[event_field]):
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
                        # A step of a multi-step agent's run: listed in the
                        # bell, not popped up.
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


async def _notify_managers(
    db: AsyncSession, run: Run, agent: Agent, *, approval_id: str, tool_name: str,
    title: str | None = None, body: str | None = None,
) -> None:
    """A request waits for the agent's managers (docs/ORG_PLAN.md F7): each is
    told — bell and Web Push — the run's owner is not asked. Best-effort."""
    from app.core.agent_access import managers_of
    title = (title or f"Approval needed: {tool_name}")[:200]
    body = (body or f"A run of '{agent.name}' wants to call '{tool_name}'. Review and approve or reject.")[:500]
    try:
        told = []
        for manager_id in await managers_of(db, agent):
            if manager_id != run.user_id:
                notification = Notification(user_id=manager_id, agent_id=agent.id, run_id=run.id,
                                            event="approval_needed", title=title, body=body)
                db.add(notification)
                told.append(notification)
        await db.commit()
        for notification in told:
            await _notify_approval_needed(
                db, user_id=notification.user_id, agent_name=agent.name, run_id=run.id, approval_id=approval_id,
                tool_name=tool_name, notification_id=notification.id, title=title, body=body)
    except Exception:
        logger.warning("approval_managers_notify_failed run=%s approval=%s", run.id, approval_id, exc_info=True)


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
    db: AsyncSession, run: Run, agent: Agent, chat_message_id: str | None = None
) -> None:
    """Queue the run's callback, if a webhook wants it (core/webhooks.py) —
    sent by deliver_webhook, never from the worker that ran the agent."""
    try:
        from app.core import webhooks
        delivery_id = await webhooks.queue_for_run(db, run, chat_message_id)
        if delivery_id:
            await db.commit()
            await webhooks.enqueue(delivery_id)
    except Exception:
        logger.exception("webhook_queue_failed run=%s agent=%s", run.id, agent.id)


@celery_app.task(
    name="deliver_webhook",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    soft_time_limit=60,
    time_limit=90,
)
def deliver_webhook_task(delivery_id: str) -> None:
    """One attempt at a webhook delivery (its retries are scheduled by it)."""
    from app.core import webhooks
    run_async(webhooks.deliver(delivery_id))


@celery_app.task(
    name="sweep_webhook_deliveries",
    soft_time_limit=60,
    time_limit=90,
)
def sweep_webhook_deliveries_task() -> None:
    from app.core import webhooks
    run_async(webhooks.sweep())


# ── Steps of multi-step agents: templates and conditions ─────


@celery_app.task(name="store_run_memory")
def store_run_memory_task(run_id: str) -> None:
    """Retired (2026-10-13): every finished run used to be copied into the
    agent's memory and recalled for whoever asked next — one person's details
    reached another. Kept registered only so messages already queued under
    this name are acknowledged instead of failing; it does nothing."""
    logger.info("store_run_memory_retired run=%s", run_id)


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


@celery_app.task(name="prune_run_checkpoints", soft_time_limit=300, time_limit=360)
def prune_run_checkpoints_task() -> None:
    """Delete the saved step state of multi-step runs that ended a while ago."""
    async def _go() -> None:
        # No checkpoint tables → the engine was never used: nothing to prune,
        # and opening the checkpointer would create them.
        async with _get_session_factory()() as db:
            if (await db.execute(text("SELECT to_regclass('checkpoints')"))).scalar() is None:
                return
        from app.workers import pipeline_runner
        pruned = await pipeline_runner.prune_checkpoints()
        if pruned:
            logger.info("run_checkpoints_pruned threads=%d", pruned)
    run_async(_go())


@celery_app.task(name="prune_agent_memories", soft_time_limit=600, time_limit=660)
def prune_agent_memories_task() -> None:
    """Delete agent memory that has expired (core/memory.prune)."""
    async def _go() -> None:
        from app.core import memory
        async with _get_session_factory()() as db:
            gone = await memory.prune(db)
        if gone:
            logger.info("agent_memories_pruned %s", " ".join(f"{k}={n}" for k, n in sorted(gone.items())))
    run_async(_go())


# ── Scheduled runs ────────────────────────────────────────────


@celery_app.task(
    name="process_due_schedules",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def process_due_schedules() -> None:
    run_async(_process_due_schedules())


@celery_app.task(
    name="deliver_schedule_result",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 2},
    soft_time_limit=60,
    time_limit=90,
)
def deliver_schedule_result_task(run_id: str) -> None:
    """Email a schedule's run result to its maker (workers/schedule_runner.py)."""
    from app.workers import schedule_runner
    run_async(schedule_runner.deliver_result(run_id))


async def _process_due_schedules() -> None:
    """Poll for due schedules and enqueue agent runs (workers/schedule_runner.py)."""
    from app.workers import schedule_runner
    await schedule_runner.process_due()


# ── Upload cleanup (safety net) ───────────────────────────


# Past the longest legitimate run: the eval batch (55-min hard limit) is the max;
# every other task type is killed by Celery far sooner. So any run still active
# beyond this is orphaned (its worker died) and safe to reclaim — regardless of
# type (normal, approval, eval/A-B/step/delegation child).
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
    eval / A-B / step / delegation child). Marks them TIMEOUT and refunds any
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
        # Whoever still watches one of them (the app, a widget) learns it ended.
        for run in orphans:
            try:
                await _publish(redis_conn, f"run:{run.id}", "done",
                               {"status": RunStatus.TIMEOUT, "result": run.error_message})
            except Exception:
                logger.warning("reaped_run_done_not_sent run=%s", run.id, exc_info=True)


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

        # 1b. An approval step still unanswered at half its time: remind its
        #     owner, once. (A tool approval is short-lived; a step can wait a day.)
        try:
            await _remind_of_waiting_steps(db, redis_conn)
        except Exception:
            logger.warning("approval_reminders_failed", exc_info=True)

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


async def _remind_of_waiting_steps(db: AsyncSession, redis_conn: aioredis.Redis) -> int:
    """One "still waiting" notification per approval step whose request is past
    half its time. Claimed with an UPDATE, so two sweeps can't both send it."""
    from app.workers.pipeline_runner import APPROVAL_TOOL
    due = (await db.execute(
        update(ApprovalRequest)
        .where(
            ApprovalRequest.status == ApprovalStatus.PENDING,
            ApprovalRequest.tool_name == APPROVAL_TOOL,
            ApprovalRequest.reminded_at.is_(None),
            ApprovalRequest.timeout_seconds >= 1200,  # a short wait needs no reminder
            ApprovalRequest.created_at
            + func.make_interval(0, 0, 0, 0, 0, 0, ApprovalRequest.timeout_seconds / 2) < func.now(),
        )
        .values(reminded_at=func.now())
        .returning(ApprovalRequest.id, ApprovalRequest.user_id, ApprovalRequest.agent_id, ApprovalRequest.run_id,
                   ApprovalRequest.tool_input, ApprovalRequest.created_at, ApprovalRequest.timeout_seconds)
    )).all()
    for row in due:
        name = str((row.tool_input or {}).get("agent_name") or "your agent")
        left = max(1, int(row.timeout_seconds / 2 // 60))
        note = Notification(
            user_id=row.user_id, agent_id=row.agent_id, run_id=row.run_id, event="approval_needed",
            title=f"Still waiting for your approval: {name}"[:200],
            body=f"The run stops if nobody answers in about {left} minutes.",
        )
        db.add(note)
        await db.flush()
        try:
            await _publish(redis_conn, f"user:{row.user_id}", "notification", {
                "id": note.id, "title": note.title, "body": note.body, "event": note.event,
                "run_id": note.run_id, "agent_id": note.agent_id, "is_read": False,
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
        except Exception:
            logger.debug("approval_reminder_publish_failed approval=%s", row.id, exc_info=True)
    await db.commit()
    if due:
        logger.info("approval_reminders_sent count=%d", len(due))
    return len(due)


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

    # Only true orphans: files uploaded for a run that was never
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
    async with _get_session_factory()() as db:
        live_runs = set((await db.execute(select(Run.id).where(Run.id.in_(run_names)))).scalars()) \
            if run_names else set()

    def _orphan(name: str) -> bool:
        if name.startswith("ab_"):
            return True  # attachments of A/B tests, which were removed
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


ACTIVITY_RETENTION_DAYS = 365   # docs/ACTIVITY_PLAN.md Q6
_ACTIVITY_PRUNE_BATCH = 5000


@celery_app.task(
    name="prune_activities",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def prune_activities_task() -> None:
    """The Activity page keeps a year of changes; older lines go."""
    run_async(_prune_activities())


async def _prune_activities() -> int:
    from app.models.activity import Activity

    redis_conn = await _get_redis()
    if not await redis_conn.set("lock:prune_activities", "1", nx=True, ex=600):
        logger.debug("Skipping prune_activities — another instance holds the lock")
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=ACTIVITY_RETENTION_DAYS)
    removed = 0
    async with _get_session_factory()() as db:
        while True:  # in batches: no long lock on a big table
            old = select(Activity.id).where(Activity.created_at < cutoff).limit(_ACTIVITY_PRUNE_BATCH)
            gone = (await db.execute(delete(Activity).where(Activity.id.in_(old.scalar_subquery())))).rowcount or 0
            await db.commit()
            removed += gone
            if gone < _ACTIVITY_PRUNE_BATCH:
                break
    if removed:
        logger.info("prune_activities removed=%d older_than_days=%d", removed, ACTIVITY_RETENTION_DAYS)
    return removed


@celery_app.task(
    name="prune_widget_records",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def prune_widget_records_task() -> None:
    """Widget visitors silent for 90 days, and widget day counts that old
    (core/widgets.prune). Conversations stay for the owner."""
    run_async(_prune_widget_records())


async def _prune_widget_records() -> None:
    from app.core import widgets
    redis_conn = await _get_redis()
    if not await redis_conn.set("lock:prune_widget_records", "1", nx=True, ex=300):
        return
    async with _get_session_factory()() as db:
        visitors, days = await widgets.prune(db)
        await db.commit()
    if visitors or days:
        logger.info("prune_widget_records visitors=%d days=%d", visitors, days)


@celery_app.task(name="check_mcp_servers", soft_time_limit=1800, time_limit=1900)
def check_mcp_servers_task() -> None:
    """The MCP servers agents use, checked every few hours: their tools, and
    whether they work — their managers hear when one breaks (tools/mcp/health)."""
    run_async(_check_mcp_servers())


async def _check_mcp_servers() -> None:
    from app.tools.mcp import health
    redis_conn = await _get_redis()
    if not await redis_conn.set("lock:check_mcp_servers", "1", nx=True, ex=1900):
        return
    try:
        checked = await health.check_due()
    finally:
        await redis_conn.delete("lock:check_mcp_servers")
    if checked:
        logger.info("check_mcp_servers checked=%d", checked)


@celery_app.task(name="purge_deleted_agents", soft_time_limit=600, time_limit=660)
def purge_deleted_agents_task() -> None:
    """Agents 30 days in the trash: their memory removed, no restoring
    (core/agent_trash, docs/AGENTS_UI_PLAN.md §7)."""
    run_async(_purge_deleted_agents())


async def _purge_deleted_agents() -> int:
    from app.core import agent_trash
    redis_conn = await _get_redis()
    if not await redis_conn.set("lock:purge_deleted_agents", "1", nx=True, ex=660):
        return 0
    try:
        async with _get_session_factory()() as db:
            purged = await agent_trash.purge_expired(db)
            await db.commit()
    finally:
        await redis_conn.delete("lock:purge_deleted_agents")
    if purged:
        logger.info("purge_deleted_agents purged=%d", purged)
    return purged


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


async def _note_document_failed(db: AsyncSession, doc: dict, message: str) -> None:
    """A document that couldn't be loaded, on the Activity page of its
    knowledge base's space. *doc*: its fields, read before any rollback."""
    from app.models.knowledge_base import KnowledgeBase
    from app.utils.activity import record_activity
    kb = await db.get(KnowledgeBase, doc["kb_id"])
    if kb is not None:
        await record_activity(db, org_id=kb.org_id, actor_id=doc["user_id"], event_type="kb.document_failed",
                              target_type="knowledge_base", target_id=kb.id, target_name=kb.name,
                              summary=f"{doc['filename']} couldn't be loaded into {kb.name}",
                              metadata={"filename": doc["filename"], "document_id": doc["id"], "reason": message[:200]})


async def _process_kb_document(doc_id: str) -> None:
    from app.models.kb_document import KBDocument, KBDocumentStatus
    from app.models.knowledge_base import KnowledgeBase
    from app.core.kb import store_chunks

    from app.models.kb_chunk import KBChunk

    async with _get_session_factory()() as db:
        result = await db.execute(select(KBDocument).where(KBDocument.id == doc_id).with_for_update())
        doc = result.scalar_one_or_none()
        if not doc:
            return
        if doc.status in KBDocumentStatus.TERMINAL:
            # A duplicate delivery of a document already done: doing it again
            # would count it twice.
            logger.info("kb_doc_already_done doc=%s status=%s", doc_id, doc.status)
            await db.rollback()
            return

        # Mark as processing (a redelivery after a crash takes it over)
        doc.status = KBDocumentStatus.PROCESSING
        doc.status_at = datetime.now(timezone.utc)
        await db.commit()
        noted = {"id": doc.id, "kb_id": doc.kb_id, "user_id": doc.user_id, "filename": doc.filename}

        async def finish(**values: Any) -> bool:
            """Only the processing → ready/error change counts: another run of
            the same document that finished first wins."""
            done = await db.execute(
                update(KBDocument)
                .where(KBDocument.id == doc_id, KBDocument.status == KBDocumentStatus.PROCESSING)
                .values(status_at=datetime.now(timezone.utc), **values)
            )
            return done.rowcount > 0

        try:
            text, chunk_as = await _extract_kb_text(doc)

            async def failed(message: str) -> None:
                # A document in error has no passages (one being replaced
                # kept its old ones until now).
                if await finish(status=KBDocumentStatus.ERROR, error_message=message):
                    await db.execute(delete(KBChunk).where(KBChunk.doc_id == doc_id))
                    await _note_document_failed(db, noted, message)
                await db.commit()

            if not text or not text.strip():
                await failed("No text content could be extracted from the file")
                return

            # Structure-aware chunks + situating context (contextual retrieval)
            chunks = chunk_document(text, chunk_as)
            if not chunks:
                await failed("Text extraction produced no usable chunks")
                return

            # Today's passage budget of the KB's space (core/kb_meter): one
            # that doesn't fit isn't processed, and costs nothing.
            from app.core import kb_meter
            kb = await db.get(KnowledgeBase, doc.kb_id)
            if kb is not None:
                space, per_day = await kb_meter.space_and_limit(db, kb)
                if not await kb_meter.reserve(space, len(chunks), per_day):
                    from app.schemas.knowledge_base import DAILY_LIMIT_MESSAGE
                    logger.info("kb_doc_over_daily_limit doc=%s space=%s n=%d", doc_id, space, len(chunks))
                    await failed(DAILY_LIMIT_MESSAGE)
                    return

            contexts = await contextualize(text, chunks, title=doc.filename)

            # Embed + store chunks in Postgres (pgvector)
            stored = await store_chunks(
                db, doc.kb_id, doc.id, [c.text for c in chunks], title=doc.filename, contexts=contexts,
            )

            # Ready, and counted in the KB's totals (ready documents only).
            # Not ours any more (another run finished it): its passages stand.
            if not await finish(status=KBDocumentStatus.READY, chunk_count=stored, error_message=None):
                await db.rollback()
                return
            await db.execute(
                update(KnowledgeBase)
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
            await db.rollback()
            # Its passages go too: a document in error isn't searched (one
            # being replaced kept its old passages until now).
            message = _kb_error_message(exc)
            if await finish(status=KBDocumentStatus.ERROR, error_message=message):
                await db.execute(delete(KBChunk).where(KBChunk.doc_id == doc_id))
                await _note_document_failed(db, noted, message)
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
    from app.models.kb_chunk import KBChunk
    from app.models.kb_document import KBDocument, KBDocumentStatus
    from app.models.knowledge_base import KnowledgeBase

    model = embeddings.model_id()
    stats = {"documents": 0, "documents_failed": 0, "chunks": 0}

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

        # Owner's notes without a current-model vector (the saved runs from
        # before are never recalled, so they aren't embedded again).
        from app.models.agent_memory import AgentMemory
        while True:
            rows = (
                await db.execute(
                    select(AgentMemory)
                    .where(AgentMemory.kind == "note",
                           or_(AgentMemory.embedding.is_(None), AgentMemory.embedding_model != model))
                    .order_by(AgentMemory.created_at)
                    .limit(64)
                )
            ).scalars().all()
            if not rows:
                break
            try:
                vectors = await embeddings.embed([r.content for r in rows], "document")
            except Exception as exc:
                logger.warning("reindex_notes_failed batch=%d err=%s", len(rows), type(exc).__name__)
                break  # provider down — the next run resumes here
            for row, vec in zip(rows, vectors):
                row.embedding, row.embedding_model = vec, model
            await db.commit()
            stats["notes"] = stats.get("notes", 0) + len(rows)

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
                        subject = f"Heedpilot {period.title()}ly Digest — {total} run{'s' if total != 1 else ''}"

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
                    subject = f"Heedpilot {period} Report — {agg.total} run{'s' if agg.total != 1 else ''}, {agg.credits} credits"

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
                            pending_emails.append((user_email, f"Heedpilot Alert: {rule.name}", html))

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


# An error rate over fewer finished runs than this is no rate (1 of 1 isn't 100%).
ALERT_MIN_RUNS = 5
_ALERT_FINISHED = (RunStatus.SUCCESS, RunStatus.ERROR, RunStatus.TIMEOUT)  # a stopped run is neither


async def _compute_metric(db: AsyncSession, rule: "AlertRule", now: datetime) -> float | None:
    """Compute the metric value for a given rule. Counts the runs its owner
    sees (their own; everyone's on an agent they manage) — not an eval's, nor
    the runs a run makes for its steps or delegations."""
    from sqlalchemy import func as sa_func
    from app.core.run_access import visible_runs
    from app.models.alert_rule import AlertMetric, AlertRule  # noqa: F811

    window_start = now - timedelta(minutes=rule.window_minutes)
    counted = [visible_runs(rule.user_id), Run.parent_run_id.is_(None),
               or_(Run.origin.is_(None), Run.origin != EVAL_ORIGIN)]
    if rule.agent_id:
        counted.append(Run.agent_id == rule.agent_id)

    if rule.metric == AlertMetric.ERROR_RATE:
        result = await db.execute(
            select(
                sa_func.count().label("total"),
                sa_func.count(case(
                    (Run.status.in_([RunStatus.ERROR, RunStatus.TIMEOUT]), 1)
                )).label("errors"),
            ).where(
                *counted,
                Run.created_at >= window_start,
                Run.status.in_(_ALERT_FINISHED),
            )
        )
        row = result.one()
        if row.total < ALERT_MIN_RUNS:
            return None
        return (row.errors / row.total) * 100  # percentage

    if rule.metric == AlertMetric.CONSECUTIVE_FAILURES:
        # Newest first by when it ended — or began, for an old run that has no
        # end time (DESC would put those NULLs first, as the latest runs).
        result = await db.execute(
            select(Run.status).where(
                *counted,
                Run.status.in_(_ALERT_FINISHED),
            ).order_by(sa_func.coalesce(Run.completed_at, Run.created_at).desc()).limit(20)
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
        # What the provider charged: a step's run included (its parent costs nothing itself).
        day_start = now - timedelta(hours=24)
        where = [visible_runs(rule.user_id), Run.created_at >= day_start]
        if rule.agent_id:
            where.append(Run.agent_id == rule.agent_id)
        result = await db.execute(select(sa_func.coalesce(sa_func.sum(Run.total_cost), 0.0)).where(*where))
        return float(result.scalar() or 0.0)

    if rule.metric == AlertMetric.AVG_DURATION:
        result = await db.execute(
            select(sa_func.avg(Run.duration_ms)).where(
                *counted,
                Run.created_at >= window_start,
                Run.status.in_(_ALERT_FINISHED),
                Run.duration_ms.isnot(None),
            )
        )
        val = result.scalar()
        return float(val) if val is not None else None

    if rule.metric == AlertMetric.RUN_COUNT:
        result = await db.execute(
            select(sa_func.count()).select_from(Run).where(
                *counted,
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


# ── Evals ────────────────────────────────────────────────────
# workers/eval_runner.py: an eval's cases are its queue; these tasks only nudge it.


@celery_app.task(
    name="run_eval",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    soft_time_limit=30,
    time_limit=45,
)
def run_eval_task(eval_run_id: str) -> None:
    """Hand out the cases of an eval that may run now (or end it)."""
    from app.workers import eval_runner
    run_async(eval_runner.advance(eval_run_id))


@celery_app.task(
    name="score_eval_case",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    soft_time_limit=240,
    time_limit=270,
)
def score_eval_case_task(run_id: str) -> None:
    """Score the eval case whose run just ended (an LLM judge may take seconds)."""
    from app.workers import eval_runner
    run_async(eval_runner.score(run_id))


@celery_app.task(name="auto_eval", soft_time_limit=60, time_limit=90)
def auto_eval_task(agent_id: str, version: int) -> None:
    """Start the suites that run after every change to the agent."""
    from app.workers import eval_runner
    run_async(eval_runner.auto_run(agent_id, version))


@celery_app.task(name="sweep_eval_runs", soft_time_limit=110, time_limit=130)
def sweep_eval_runs_task() -> None:
    """Score cases whose run ended unnoticed, and advance evals nobody is advancing."""
    async def _go() -> None:
        redis_conn = await _get_redis()
        if not await redis_conn.set("lock:sweep_eval_runs", "1", nx=True, ex=110):
            return
        from app.workers import eval_runner
        await eval_runner.sweep()
    run_async(_go())


async def _finalize_eval_run(db: AsyncSession, eval_run: Any, total_cases: int, *,
                             interrupted: str | None = None) -> None:
    """Totals from the results that were saved, and how the eval ended:
    cancelled, failed (every case errored), partial (not every case ran — out
    of time, or *interrupted*), or completed."""
    from app.models.eval import EvalCaseResult, EvalRun, EvalStatus
    was_cancelled = (
        await db.execute(select(EvalRun.status).where(EvalRun.id == eval_run.id))
    ).scalar_one() == EvalStatus.CANCELLED
    result_rows = (
        await db.execute(
            select(EvalCaseResult.case_index, EvalCaseResult.passed, EvalCaseResult.score, EvalCaseResult.status,
                   EvalCaseResult.total_cost)
            .where(EvalCaseResult.eval_run_id == eval_run.id,
                   EvalCaseResult.status.in_(("success", "error", "timeout")))
        )
    ).all()
    scores = [r.score for r in result_rows if r.score is not None]
    any_success = any(r.status == "success" for r in result_rows)
    # Credits actually charged to the runs of this eval (resume-safe). A
    # multi-step agent's run costs nothing itself: what its steps cost is in Run.pipeline.
    case_runs = (
        await db.execute(
            select(Run.credits_used, Run.pipeline)
            .select_from(EvalCaseResult)
            .join(Run, EvalCaseResult.run_id == Run.id)
            .where(EvalCaseResult.eval_run_id == eval_run.id)  # every case run, scored or not: all were charged
        )
    ).all()
    # Counted per case: a case passes when every run of it passed, is flaky
    # when its runs disagree, and fails otherwise.
    by_case: dict[int, list[bool]] = {}
    for r in result_rows:
        by_case.setdefault(r.case_index, []).append(bool(r.passed))
    eval_run.passed = sum(1 for v in by_case.values() if all(v))
    eval_run.flaky = sum(1 for v in by_case.values() if any(v) and not all(v))
    eval_run.failed = sum(1 for v in by_case.values() if not any(v))
    eval_run.completed_cases = len(result_rows)
    eval_run.avg_score = round(sum(scores) / len(scores), 3) if scores else None
    eval_run.total_cost = round(sum(float(r.total_cost or 0) for r in result_rows), 6)
    eval_run.total_credits_used = int(sum((r.credits_used or 0) + int((r.pipeline or {}).get("credits") or 0)
                                          for r in case_runs))
    if was_cancelled:
        eval_run.status = EvalStatus.CANCELLED
    elif result_rows and not any_success:
        eval_run.status = EvalStatus.FAILED
        eval_run.error_message = interrupted or "All cases errored"
    elif len(result_rows) < total_cases:
        eval_run.status = EvalStatus.PARTIAL
        eval_run.error_message = interrupted or (
            f"{len(result_rows)} of {total_cases} case runs finished")
    elif interrupted and not result_rows:
        eval_run.status = EvalStatus.FAILED
        eval_run.error_message = interrupted
    else:
        eval_run.status = EvalStatus.COMPLETED
    eval_run.completed_at = datetime.now(timezone.utc)
    await db.commit()


def _notify_eval_ended(db: AsyncSession, eval_run: Any, suite_name: str, agent_id: str, regressed: int = 0) -> None:
    from app.models.eval import EvalStatus
    ok = eval_run.status == EvalStatus.COMPLETED and not regressed
    title = {EvalStatus.COMPLETED: "Eval run finished", EvalStatus.PARTIAL: "Eval run finished — not every case ran",
             EvalStatus.CANCELLED: "Eval run cancelled"}.get(eval_run.status, "Eval run failed")
    if regressed:
        title = f"Eval found {regressed} regression{'s' if regressed > 1 else ''}"
    if getattr(eval_run, "draft", None):
        # Nothing was saved: this tested settings the owner is still editing.
        title = title.replace("Eval run", "Test of unsaved changes").replace("Eval found", "Unsaved changes have")
    body = "Eval '%s': %d passed / %d failed" % (html_escape(suite_name[:100]), eval_run.passed, eval_run.failed)
    if getattr(eval_run, "flaky", 0):
        body += " / %d flaky" % eval_run.flaky
    if regressed:
        body += " — %d passed before and fail now" % regressed
    if getattr(eval_run, "draft", None):
        body += " (unsaved changes — nothing was saved)"
    db.add(Notification(
        user_id=eval_run.user_id, agent_id=agent_id,
        event="eval_complete" if ok else "eval_failed", title=title, body=body + ".",
    ))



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


# ── Batch runs ───────────────────────────────────────────────
# workers/batch_runner.py: no task watches a batch; these two only nudge it.


@celery_app.task(
    name="advance_batch",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    soft_time_limit=30,
    time_limit=45,
)
def advance_batch_task(batch_id: str) -> None:
    """Hand out the items of a batch that may run now."""
    from app.workers import batch_runner
    run_async(batch_runner.advance(batch_id))


@celery_app.task(name="sweep_batches", soft_time_limit=55, time_limit=70)
def sweep_batches_task() -> None:
    """Record batch items whose run ended unnoticed, and advance batches nobody is advancing."""
    async def _go() -> None:
        redis_conn = await _get_redis()
        if not await redis_conn.set("lock:sweep_batches", "1", nx=True, ex=55):
            return
        from app.workers import batch_runner
        await batch_runner.sweep()
    run_async(_go())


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
