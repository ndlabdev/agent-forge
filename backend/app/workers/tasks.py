import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone, timedelta

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)
from sqlalchemy import case, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.config import get_settings
from app.core import memory
from app.core.engine import AgentEngine, TIMEOUT_SECONDS
from app.models.agent import Agent
from app.models.agent_memory import AgentMemory
from app.models.credit_transaction import CreditTransaction
from app.models.agent_webhook import AgentWebhook
from app.models.notification import Notification
from app.models.notification_setting import NotificationSetting
from app.models.organization import Organization
from app.models.run import Run
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.utils.crypto import decrypt_api_key
from app.workers.celery_app import celery_app

settings = get_settings()

# Lazy init — engine created after Celery fork, not in parent process.
# SQLAlchemy async engine must NOT be shared across forked processes.
_engine = None
_session_factory = None


def _get_session_factory() -> async_sessionmaker:
    global _engine, _session_factory
    if _session_factory is None:
        _engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
        _session_factory = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)
    return _session_factory


async def _publish(conn: aioredis.Redis, channel: str, event: str, data: dict) -> None:
    await conn.publish(channel, json.dumps({"event": event, "data": data}))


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
)
def run_agent_task(self, run_id: str) -> None:
    asyncio.run(_execute(run_id))


async def _execute(run_id: str) -> None:
    redis_conn = await aioredis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        await _execute_inner(run_id, redis_conn)
    finally:
        await redis_conn.aclose()


async def _execute_inner(run_id: str, redis_conn: aioredis.Redis) -> None:
    emit = _make_emit(redis_conn, run_id)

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

        if not agent or not user:
            await _fail(db, run, "SETUP_ERROR", "Agent or user not found")
            await emit("done", {"status": "error", "result": "SETUP_ERROR: Agent or user not found"})
            return

        # Resolve org for org agents (determines tier + credit pool)
        org: Organization | None = None
        if agent.org_id:
            org_result = await db.execute(
                select(Organization).where(Organization.id == agent.org_id, Organization.is_active == True)  # noqa: E712
            )
            org = org_result.scalar_one_or_none()

        effective_tier = org.tier if org else user.tier

        # Determine model and credit cost before deducting
        from app.core.llm_router import select_model, get_credit_cost, get_provider
        model = select_model(effective_tier, agent.model_preference, run.task)
        credit_cost = get_credit_cost(model)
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
                user_api_key = decrypt_api_key(byok_key.encrypted_key)
            except Exception:
                await _fail(db, run, "BYOK_ERROR", "Failed to decrypt your API key. Please re-add it.")
                await emit("done", {"status": "error", "result": "BYOK_ERROR: Failed to decrypt API key"})
                return
            byok_key.last_used_at = datetime.now(timezone.utc)

        # Skip credit deduction for BYOK users
        if user_api_key:
            await db.commit()
        elif org:
            # Org agent: deduct from org credit pool
            updated = await db.execute(
                update(Organization)
                .where(Organization.id == org.id, Organization.credits >= credit_cost)
                .values(credits=Organization.credits - credit_cost)
                .returning(Organization.credits)
            )
            await db.commit()

            row = updated.fetchone()
            if row is None:
                await _fail(db, run, "INSUFFICIENT_CREDITS", f"Org needs {credit_cost} credits for {model}")
                await emit("done", {"status": "error", "result": "INSUFFICIENT_CREDITS"})
                return

            balance_after = row[0]

            db.add(CreditTransaction(
                user_id=user.id,
                org_id=org.id,
                type="deduction",
                amount=-credit_cost,
                balance_after=balance_after,
                description=f"Org agent run: {agent.name} ({model})",
                run_id=run.id,
                reference_id=run.id,
            ))
            await db.commit()
        else:
            # Personal agent: deduct from user credits
            updated = await db.execute(
                update(User)
                .where(User.id == user.id, User.credits >= credit_cost)
                .values(credits=User.credits - credit_cost)
                .returning(User.credits)
            )
            await db.commit()

            row = updated.fetchone()
            if row is None:
                await _fail(db, run, "INSUFFICIENT_CREDITS", f"Need {credit_cost} credits for {model}")
                await emit("done", {"status": "error", "result": "INSUFFICIENT_CREDITS"})
                return

            balance_after = row[0]

            db.add(CreditTransaction(
                user_id=user.id,
                type="deduction",
                amount=-credit_cost,
                balance_after=balance_after,
                description=f"Agent run: {agent.name} ({model})",
                run_id=run.id,
                reference_id=run.id,
            ))
            await db.commit()

        # Mark run as running
        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        run.timeout_at = datetime.now(timezone.utc) + timedelta(seconds=TIMEOUT_SECONDS)
        await emit("status_change", {"status": "running"})
        await db.commit()

        # Execute engine
        start_ms = _now_ms()
        try:
            engine = AgentEngine()
            result_text, steps, total_tokens, total_cost, model_used = await engine.run(
                agent=agent,
                run=run,
                user_tier=effective_tier,
                db=db,
                emit=emit,
                user_api_key=user_api_key,
            )

            credits_used = 0 if user_api_key else credit_cost

            run.status = "success"
            run.result = result_text
            run.steps = steps
            run.total_tokens = total_tokens
            run.total_cost = total_cost
            run.credits_used = credits_used
            run.model_used = model_used
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)

            await _update_agent_stats(db, agent.id, success=True)

            # Store run as long-term memory (ChromaDB + PostgreSQL audit)
            embedding_id = await memory.store(agent.id, run.id, run.task, result_text)
            db.add(AgentMemory(
                agent_id=agent.id,
                run_id=run.id,
                content=f"Task: {run.task[:300]}\n\nResult: {result_text[:500]}",
                memory_type="run",
                embedding_id=embedding_id,
            ))

            await emit("done", {"status": "success", "result": result_text})

        except TimeoutError:
            run.status = "timeout"
            run.error_message = "Task exceeded time limit"
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)
            await _update_agent_stats(db, agent.id, success=False)
            await emit("done", {"status": "timeout", "result": "Task exceeded time limit"})

        except Exception as exc:
            logger.exception("Run %s failed", run.id)
            # Sanitize error — don't leak internal details to user
            user_message = _sanitize_error(str(exc))
            run.status = "error"
            run.error_message = user_message
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)
            await _update_agent_stats(db, agent.id, success=False)
            await emit("done", {"status": "error", "result": user_message})

        await db.commit()

        # Send notification (decoupled — never fails the run)
        await _send_run_notification(db, run, agent, user)

        # Send webhook callback (decoupled — never fails the run)
        await _send_webhook_callback(db, run, agent)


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


async def _fail(db: AsyncSession, run: Run, code: str, message: str) -> None:
    run.status = "error"
    run.error_message = f"{code}: {message}"
    run.completed_at = datetime.now(timezone.utc)
    await db.commit()


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


_SAFE_ERROR_PREFIXES = [
    "Budget limit exceeded",
    "Max steps",
    "Exceeded MAX_TOOL_CALLS",
]


def _sanitize_error(raw: str) -> str:
    """Return a user-safe error message. Hide internal details."""
    for prefix in _SAFE_ERROR_PREFIXES:
        if raw.startswith(prefix):
            return raw[:200]
    return "An internal error occurred while running your agent. Please try again."


# ── Run notifications ─────────────────────────────────────────


_EVENT_MAP = {"success": "on_success", "error": "on_failure", "timeout": "on_timeout"}

_TITLE_MAP = {
    "success": "Run completed successfully",
    "error": "Run failed",
    "timeout": "Run timed out",
}


async def _send_run_notification(
    db: AsyncSession, run: Run, agent: Agent, user: User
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
            db.add(Notification(
                user_id=user.id,
                agent_id=agent.id,
                run_id=run.id,
                event=run.status,
                title=title,
                body=body,
            ))
            await db.commit()

            # Prune old notifications — keep max 200 per user (ID-based to avoid
            # off-by-one when multiple notifications share the same timestamp)
            _MAX_NOTIFICATIONS = 200
            from sqlalchemy import delete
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

        # Email notification
        if setting and setting.channel_email and user.email:
            from html import escape
            from app.utils.email import send_email

            html = (
                f"<h2>{escape(title)}</h2>"
                f"<p><strong>Task:</strong> {escape(body)}</p>"
                f"<p><strong>Status:</strong> {escape(run.status)}</p>"
                f"<p><a href=\"{settings.FRONTEND_URL}/runs/{run.id}\">View run details</a></p>"
            )
            await send_email(user.email, title, html)

    except Exception:
        logger.exception("Failed to send notification for run %s", run.id)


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
        import json
        import httpx
        from app.tools._ssrf import check_ssrf
        from app.utils.crypto import decrypt_api_key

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
            "task": run.task[:500],
            "result": (run.result or run.error_message or "")[:1000],
            "status": run.status,
            "duration_ms": run.duration_ms,
            "timestamp": run.completed_at.isoformat() if run.completed_at else None,
        }

        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Host": parsed.hostname or "",
        }
        if webhook.callback_secret:
            secret = decrypt_api_key(webhook.callback_secret)
            signature = hmac.new(
                secret.encode(),
                json.dumps(payload, sort_keys=True).encode(),
                hashlib.sha256,
            ).hexdigest()
            headers["X-Webhook-Signature"] = signature

        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            await client.post(safe_url, json=payload, headers=headers)

        webhook.last_callback_at = datetime.now(timezone.utc)
        await db.commit()

    except Exception:
        logger.exception("Failed to send webhook callback for run %s", run.id)


# ── Workflow orchestrator ─────────────────────────────────────


@celery_app.task(
    name="run_workflow",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def run_workflow_task(self, workflow_run_id: str) -> None:
    asyncio.run(_execute_workflow(workflow_run_id))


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


async def _execute_workflow(workflow_run_id: str) -> None:
    redis_conn = await aioredis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        await _execute_workflow_inner(workflow_run_id, redis_conn)
    finally:
        await redis_conn.aclose()


async def _execute_workflow_inner(workflow_run_id: str, redis_conn: aioredis.Redis) -> None:
    from app.models.workflow import Workflow
    from app.models.workflow_run import WorkflowRun

    channel = f"workflow_run:{workflow_run_id}"

    async with _get_session_factory()() as db:
        result = await db.execute(select(WorkflowRun).where(WorkflowRun.id == workflow_run_id))
        wf_run = result.scalar_one_or_none()
        if not wf_run:
            return

        wf_result = await db.execute(select(Workflow).where(Workflow.id == wf_run.workflow_id))
        workflow = wf_result.scalar_one_or_none()
        if not workflow:
            wf_run.status = "error"
            wf_run.error_message = "Workflow definition not found"
            wf_run.completed_at = datetime.now(timezone.utc)
            await db.commit()
            await _publish(redis_conn, channel, "done", {"status": "error", "result": "Workflow not found"})
            return

        wf_run.status = "running"
        wf_run.started_at = datetime.now(timezone.utc)
        await db.commit()
        await _publish(redis_conn, channel, "status_change", {"status": "running"})

        steps = workflow.steps
        step_results: dict[int, str] = {}
        start_ms = _now_ms()
        total_credits = 0
        total_cost = 0.0

        for step_def in steps:
            step_num = step_def["step_number"]
            agent_id = step_def["agent_id"]
            task_template = step_def["task_template"]
            on_error = step_def.get("on_error", "stop")

            wf_run.current_step = step_num
            await db.commit()

            resolved_task = _resolve_template(task_template, wf_run.input, step_results)

            await _publish(redis_conn, channel, "step_start", {
                "step": step_num,
                "agent_id": agent_id,
                "task": resolved_task[:200],
            })

            child_run = Run(
                agent_id=agent_id,
                user_id=wf_run.user_id,
                task=resolved_task,
                status="pending",
                workflow_run_id=wf_run.id,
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

            if child_run.status == "success":
                step_results[step_num] = child_run.result or ""
            else:
                if on_error == "stop":
                    wf_run.status = "error"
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

        # All steps completed
        last_result = step_results.get(len(steps), "")
        wf_run.status = "success"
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


@celery_app.task(name="process_due_schedules")
def process_due_schedules() -> None:
    asyncio.run(_process_due_schedules())


async def _process_due_schedules() -> None:
    """Poll for due schedules and enqueue agent runs."""
    from croniter import croniter
    import zoneinfo
    from app.models.agent_schedule import AgentSchedule

    # Distributed lock — prevent double-fire from concurrent workers
    redis_conn = await aioredis.Redis.from_url(settings.REDIS_URL)
    try:
        lock_acquired = await redis_conn.set("lock:process_due_schedules", "1", nx=True, ex=120)
        if not lock_acquired:
            logger.debug("process_due_schedules lock held by another worker, skipping")
            return
    finally:
        await redis_conn.aclose()

    now = datetime.now(timezone.utc)

    async with _get_session_factory()() as db:
        result = await db.execute(
            select(AgentSchedule).where(
                AgentSchedule.is_active == True,  # noqa: E712
                AgentSchedule.next_run_at <= now,
            )
        )
        schedules = result.scalars().all()

        from app.core.llm_router import get_concurrent_limit, get_credit_cost, select_model, get_provider
        from sqlalchemy import func as sa_func

        for schedule in schedules:
            try:
                # Load user for tier/credit checks
                user_result = await db.execute(select(User).where(User.id == schedule.user_id))
                sched_user = user_result.scalar_one_or_none()
                if not sched_user or not sched_user.is_active:
                    logger.warning(
                        "Skipping schedule %s — user %s not found or inactive",
                        schedule.id, schedule.user_id,
                    )
                    continue

                # Load agent for model preference
                agent_result = await db.execute(select(Agent).where(Agent.id == schedule.agent_id))
                schedule_agent = agent_result.scalar_one_or_none()
                if not schedule_agent or not schedule_agent.is_active:
                    logger.warning("Skipping schedule %s — agent %s not found or inactive", schedule.id, schedule.agent_id)
                    continue

                # Resolve org for org agents
                sched_org: Organization | None = None
                if schedule_agent.org_id:
                    org_res = await db.execute(
                        select(Organization).where(Organization.id == schedule_agent.org_id, Organization.is_active == True)  # noqa: E712
                    )
                    sched_org = org_res.scalar_one_or_none()

                sched_tier = sched_org.tier if sched_org else sched_user.tier

                # Check concurrent run limit
                active_count_result = await db.execute(
                    select(sa_func.count()).select_from(Run).where(
                        Run.user_id == schedule.user_id,
                        Run.status.in_(["pending", "running"]),
                    )
                )
                concurrent_limit = get_concurrent_limit(sched_tier)

                if (active_count_result.scalar() or 0) >= concurrent_limit:
                    logger.warning(
                        "Skipping schedule %s — user %s at concurrent limit",
                        schedule.id, schedule.user_id,
                    )
                    continue

                # Credit pre-check — check BYOK key matches agent's provider
                agent_model = select_model(sched_tier, schedule_agent.model_preference, schedule.task_description)
                agent_provider = get_provider(agent_model)
                byok_result = await db.execute(
                    select(UserApiKey.id).where(
                        UserApiKey.user_id == schedule.user_id,
                        UserApiKey.provider == agent_provider,
                        UserApiKey.is_active == True,  # noqa: E712
                    ).limit(1)
                )
                has_byok = byok_result.scalar_one_or_none() is not None

                if not has_byok:
                    min_cost = get_credit_cost(agent_model)
                    available = sched_org.credits if sched_org else sched_user.credits
                    if available < min_cost:
                        logger.warning(
                            "Skipping schedule %s — insufficient credits (%d)",
                            schedule.id, available,
                        )
                        continue

                # Create a run for this schedule
                run = Run(
                    agent_id=schedule.agent_id,
                    user_id=schedule.user_id,
                    task=schedule.task_description,
                    status="pending",
                    schedule_id=schedule.id,
                )
                db.add(run)

                # Compute next run time
                tz = zoneinfo.ZoneInfo(schedule.timezone)
                cron = croniter(schedule.cron_expression, datetime.now(tz))
                next_run = cron.get_next(datetime).astimezone(timezone.utc)

                await db.execute(
                    update(AgentSchedule)
                    .where(AgentSchedule.id == schedule.id)
                    .values(
                        next_run_at=next_run,
                        last_run_at=now,
                        total_runs=AgentSchedule.total_runs + 1,
                    )
                )

                await db.commit()
                await db.refresh(run)

                # Enqueue the agent task
                run_agent_task.delay(run.id)

                logger.info(
                    "Scheduled run created: schedule=%s agent=%s run=%s",
                    schedule.id, schedule.agent_id, run.id,
                )
            except Exception:
                await db.rollback()
                logger.exception("Failed to process schedule %s", schedule.id)
