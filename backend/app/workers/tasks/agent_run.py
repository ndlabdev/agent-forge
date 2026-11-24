"""Running an agent: the run_agent / resume_agent_run tasks and the end-to-end
execution of one run (load, checks, preflight, the engine, the outcome).
"""
import dataclasses
import logging
import time
from datetime import datetime, timezone

import redis.asyncio as aioredis
from sqlalchemy import func, select

from app.core import guardrails, run_billing, run_cancel, run_timing
from app.core.engine import AgentEngine
from app.core.providers.errors import quota_exhausted, sanitize_error
from app.core.run_state import EngineSuspended
from app.models.agent import Agent
from app.models.organization import Organization
from app.models.run import MAX_WAITING_PER_AGENT, Run, RunStatus
from app.models.user import User
from app.schemas.pipeline import has_approval_step
from app.utils.audit import record_audit
from app.workers.celery_app import celery_app
from app.workers.loop import run_async
from app.workers.tasks import infra
from app.workers.tasks.credits import _release_credits, _tool_credits
from app.workers.tasks.notifications import (
    _check_usage_alerts,
    _notify_approval_needed,
    _notify_managers,
)
from app.workers.tasks.origins import EVAL_ORIGIN, WIDGET_ORIGIN
from app.workers.tasks.run_finish import _fail_run, _finish_run, _suspend_run
from app.workers.tasks.run_prepare import (
    _claim_paused_run,
    _prepare_new_run,
    _prepare_resumed_run,
    _prompt_unavailable,
)

logger = logging.getLogger(__name__)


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
    deadline_at: float | None = None,
) -> None:
    redis_conn = await infra._get_redis()
    try:
        await _execute_inner(
            run_id, redis_conn, history=history, chat_message_id=chat_message_id,
            allow_suspend=allow_suspend, resume=resume, deadline_at=deadline_at,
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
    deadline_at: float | None = None,
) -> None:
    """Execute (or resume) one run end to end.

    allow_suspend: the engine may pause the run on a tool approval
        (WAITING_APPROVAL + Run.resume_state) instead of blocking this worker.
        Only top-level runs and chat turns pass True — nested callers
        (the steps of a multi-step agent, delegation children) await the result inline.
    resume: continue a WAITING_APPROVAL run whose approval has been decided
        or has expired. Credits stay reserved across the pause.
    deadline_at: when the run must be done by — a sub-agent's run, from its
        caller (core/collaboration.py); None: its own time budget only.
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
    emit = infra._make_emit(redis_conn, run_id)

    load_started = time.perf_counter()
    async with infra._get_session_factory()() as db:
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
                deadline_at=deadline_at,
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
        start_ms = int(run.started_at.timestamp() * 1000) if resume and run.started_at else infra._now_ms()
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
                # The run may not spend more than its payer's credits cover.
                credit_budget = (
                    run_billing.affordable_usd(await run_billing.balance(db, credit_txn), credit_cost)
                    if credit_txn else None
                )
                engine = AgentEngine()
                engine_result = await engine.run(
                    agent=agent,
                    run=run,
                    user_tier=effective_tier,
                    model=model,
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
                    deadline_at=deadline_at,
                    credit_budget=credit_budget,
                )

            # Model credits for the run (none with BYOK) — more when its model
            # use cost more (core/run_billing.py) — + credits charged per
            # generated image (charged by the tool itself, see image_billing).
            credits_used = await _model_credits(
                db, run, credit_txn, 0 if user_api_key else credit_cost,
                engine_result.total_cost, engine_result.steps,
            ) + _tool_credits(engine_result.steps)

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
            run.duration_ms = infra._now_ms() - start_ms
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
            from app.core.tool_label import tool_label
            label = await tool_label(db, exc.approval["tool_name"])
            approval_notification = _suspend_run(
                db, run, agent, exc, byok=bool(user_api_key), for_managers=for_managers, label=label)

        except run_cancel.RunCancelled as exc:
            # Stopped by a person between two steps. Once it has called the
            # model it is charged as a finished run is (what it streamed was
            # work done); stopped before its first step, it costs nothing.
            run.status = RunStatus.CANCELLED
            run.resume_state = None
            run.error_message = "Stopped"
            run.duration_ms = infra._now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)
            agent_stats_success = None
            if exc.worked:
                run.total_cost = getattr(exc, "total_cost", run.total_cost)
                run.total_tokens = getattr(exc, "total_tokens", run.total_tokens)
                run.credits_used = await _model_credits(
                    db, run, credit_txn, 0 if user_api_key else credit_cost,
                    float(run.total_cost or 0), getattr(exc, "steps", None),
                )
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
            run.duration_ms = infra._now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)
            agent_stats_success = False
            await _release_credits(db, credit_txn, user, org, credit_cost, run.id)
            done_event = {"status": "timeout", "result": "Task exceeded time limit"}
            logger.warning("run_failed run=%s status=timeout duration=%dms", run.id, run.duration_ms)

        except Exception as exc:
            logger.error("run_failed run=%s error_type=%s", run.id, type(exc).__name__, exc_info=True)
            user_message = sanitize_error(exc, is_byok=bool(user_api_key))
            if not user_api_key and quota_exhausted(exc):
                # The platform's quota with this provider is gone: route the next runs elsewhere.
                from app.core import provider_health
                from app.core.llm_router import get_provider
                from app.core.providers.errors import quota_model
                try:
                    if quota_model(exc):
                        # Only this model's quota (Google counts it per model).
                        await provider_health.mark_model_out(redis_conn, model)
                    else:
                        await provider_health.mark_out(redis_conn, get_provider(model))
                except ValueError:
                    pass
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
            run.duration_ms = infra._now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)
            agent_stats_success = False
            if isinstance(exc, run_billing.BudgetExceeded):
                # It worked up to its cost limit: charged for that, not refunded.
                run.total_cost = getattr(exc, "total_cost", run.total_cost)
                run.total_tokens = getattr(exc, "total_tokens", run.total_tokens)
                run.credits_used = await _model_credits(
                    db, run, credit_txn, 0 if user_api_key else credit_cost,
                    float(run.total_cost or 0), run.steps,
                ) + _tool_credits(run.steps)
                if credit_txn:
                    credit_txn.type = "deduction"
                    credit_txn.description = f"Agent run (cost limit): {agent.name} ({model})"
            else:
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
                await _notify_managers(db, run, agent, approval_id=ap["id"], tool_name=label)
            else:
                await _notify_approval_needed(
                    db, user_id=run.user_id, agent_name=agent.name, run_id=run.id,
                    approval_id=ap["id"], tool_name=label,
                    notification_id=approval_notification.id,
                )
            return

        await _finish_run(
            db, run, agent, user, redis_conn, emit,
            done_event=done_event, chat_message_id=chat_message_id,
            agent_stats_success=agent_stats_success, user_upload_paths=user_upload_paths,
        )


async def _model_credits(db, run: Run, credit_txn, base: int, total_cost: float, steps: list[dict] | None) -> int:
    """The run's model credits: *base* (its model's, reserved), or more when
    its model use cost more — the difference taken now, as far as the credits
    left go (core/run_billing.py). A row of a list: what its list comes to by
    then. 0 with your own key."""
    if credit_txn is None:
        return base  # 0: your own key
    cost = run_billing.model_cost(total_cost, steps)
    if run.batch_id and run.mode != "research":
        return await run_billing.settle_list_row(
            db, credit_txn, batch_id=run.batch_id, hold=base, cost=cost, run_id=run.id)
    owed = run_billing.credits_for(base, cost)
    if owed <= base:
        return base
    taken = await run_billing.charge_over(db, credit_txn, owed - base, run_id=run.id, cost=cost, base=base)
    return base + taken
