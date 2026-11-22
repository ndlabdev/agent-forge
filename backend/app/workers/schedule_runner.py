"""Run agents on their schedules.

Every minute `process_due` hands out the schedules that are due: each becomes
an ordinary run (`runs.schedule_id`), claimed atomically so two ticks never
make two runs. When a run of a schedule ends, `on_run_ended` records how it
went; a schedule that fails MAX_FAILURES_IN_A_ROW times in a row pauses itself
and says why, once.

A schedule runs only while the person who made it may still use its agent
(`can_run_unattended`): someone who left the organization, or lost the agent, no
longer runs it on the organization's credits.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
import zoneinfo
from datetime import datetime, timedelta, timezone
from html import escape as html_escape
from typing import Any

from croniter import croniter
from sqlalchemy import exists, func, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent_access import can_run_unattended
from app.models.agent import Agent
from app.models.agent_schedule import AgentSchedule
from app.models.notification import Notification
from app.models.organization import Organization
from app.models.run import Run, RunStatus
from app.models.user import User
from app.workers import tasks

logger = logging.getLogger(__name__)

MAX_FAILURES_IN_A_ROW = 5
FAILED = frozenset({RunStatus.ERROR, RunStatus.TIMEOUT})

PAUSED_FAILURES, PAUSED_ACCESS = "failures", "access_lost"
SKIP_CREDITS, SKIP_CONCURRENCY, SKIP_RUNNING, SKIP_LATE = "credits", "concurrency", "still_running", "late"
SKIP_WORDS = {
    SKIP_CREDITS: "there weren't enough credits",
    SKIP_CONCURRENCY: "your plan's runs at once were all in use",
    SKIP_RUNNING: "its previous run hadn't finished",
    SKIP_LATE: "it couldn't start in time",
}

# A due schedule may start this late: half its interval, at most an hour.
# Later than that it waits for its next time (a 9:00 report never runs at 15:00).
MAX_LATE = timedelta(hours=1)
TICK = timedelta(seconds=60)
# Schedules handed out per transaction, and how long one tick may go on
# (under its 120 s lock).
BATCH = 200
TICK_BUDGET_SECONDS = 90


def _session() -> Any:
    return tasks.infra._get_session_factory()()


# ── The task a run gets ──────────────────────────────────────

_VARIABLE = re.compile(r"\{\{\s*(date|time|weekday|last_run_date)\s*\}\}")


def render_task(task: str, tz_name: str, at: datetime, last_success: datetime | None) -> str:
    """The schedule's task with its variables filled in, in the schedule's time
    zone: {{date}} 2026-10-14, {{time}} 09:00, {{weekday}} Tuesday,
    {{last_run_date}} the date of the last successful run ("never"). Plain
    replacement — nothing is evaluated; anything else stays as written."""
    tz = zoneinfo.ZoneInfo(tz_name)
    local = at.astimezone(tz)
    values = {
        "date": local.strftime("%Y-%m-%d"),
        "time": local.strftime("%H:%M"),
        "weekday": local.strftime("%A"),
        "last_run_date": last_success.astimezone(tz).strftime("%Y-%m-%d") if last_success else "never",
    }
    return _VARIABLE.sub(lambda m: values[m.group(1)], task)


async def last_success_at(db: AsyncSession, schedule_id: str) -> datetime | None:
    return (await db.execute(
        select(Run.completed_at).where(Run.schedule_id == schedule_id, Run.status == RunStatus.SUCCESS,
                                       Run.parent_run_id.is_(None))
        .order_by(Run.completed_at.desc()).limit(1))).scalar_one_or_none()


def next_run_after(cron_expression: str, tz_name: str, after: datetime | None = None) -> datetime:
    """The next time the schedule fires after *after* (now), in UTC."""
    tz = zoneinfo.ZoneInfo(tz_name)
    start = (after or datetime.now(timezone.utc)).astimezone(tz)
    return croniter(cron_expression, start).get_next(datetime).astimezone(timezone.utc)


# ── Who may run it (core/agent_access.can_run_unattended) ─────────


async def pause_for_org_exit(db: AsyncSession, org_id: str, user_id: str) -> int:
    """Someone left (or was removed from) an organization: their schedules on
    its agents stop now. The caller commits. Returns how many were paused."""
    paused = (await db.execute(
        update(AgentSchedule).where(
            AgentSchedule.user_id == user_id, AgentSchedule.is_active.is_(True),
            AgentSchedule.agent_id.in_(select(Agent.id).where(Agent.org_id == org_id)),
        ).values(is_active=False, next_run_at=None, paused_reason=PAUSED_ACCESS,
                 paused_detail="You are no longer a member of the organization that owns this agent.")
        .returning(AgentSchedule.id))).scalars().all()
    if paused:
        logger.info("schedules_paused_org_exit org=%s user=%s count=%d", org_id, user_id, len(paused))
    return len(paused)


def _pause(schedule: AgentSchedule, reason: str, detail: str) -> None:
    schedule.is_active = False
    schedule.next_run_at = None
    schedule.paused_reason = reason
    schedule.paused_detail = detail[:500]


async def _note_paused(db: AsyncSession, schedule: AgentSchedule, agent: Agent | None, why: str, **meta) -> None:
    """Heedpilot paused a schedule: on the Activity page of its agent's space,
    as its maker's (whose schedule it is). Never the run's error text."""
    if agent is None:
        return
    from app.utils.activity import record_activity
    name = schedule.name or schedule.cron_expression
    await record_activity(db, org_id=agent.org_id, actor_id=schedule.user_id, event_type="schedule.auto_paused",
                          target_type="schedule", target_id=schedule.id, target_name=name, agent_id=agent.id,
                          summary=f"schedule {name} of {agent.name} was paused: {why}",
                          metadata={"agent": agent.name, "by": "heedpilot", "why": why, **meta})


def _label(schedule: AgentSchedule, agent_name: str) -> str:
    # Plain text (the app shows notifications as text); an email escapes it.
    return (schedule.name or agent_name or "schedule")[:80]


# ── Handing out due schedules ────────────────────────────────


def late_allowed(schedule: AgentSchedule) -> timedelta:
    """How late this schedule may start: half its interval, at most MAX_LATE."""
    # The interval is the gap between the cron's own times around when it was
    # due (a weekday schedule's Friday → Monday gap counts as such).
    tz = zoneinfo.ZoneInfo(schedule.timezone)
    due = schedule.next_run_at.astimezone(tz)
    before = croniter(schedule.cron_expression, due + timedelta(seconds=1)).get_prev(datetime)
    after = croniter(schedule.cron_expression, before).get_next(datetime)
    return min((after - before) / 2, MAX_LATE)


def _skip(db: AsyncSession, schedule: AgentSchedule, agent: Agent, reason: str, now: datetime) -> None:
    """It came due and won't run this time: record why, move on to its next
    time, and say so — once a streak (until it runs again)."""
    missed = schedule.next_run_at
    schedule.next_run_at = next_run_after(schedule.cron_expression, schedule.timezone, now)
    schedule.skipped_count = (schedule.skipped_count or 0) + 1
    schedule.last_skipped_at = now
    schedule.last_skip_reason = reason
    if not schedule.skip_notified:
        schedule.skip_notified = True
        local = missed.astimezone(zoneinfo.ZoneInfo(schedule.timezone)).strftime("%a %d %b %H:%M")
        db.add(Notification(
            user_id=schedule.user_id, agent_id=agent.id, event="schedule_skipped",
            title=f"Schedule '{_label(schedule, agent.name)}' didn't run"[:200],
            body=f"It was due {local} ({schedule.timezone}) but didn't run: {SKIP_WORDS[reason]}. "
                 f"It runs again at its next time."[:500]))
    logger.info("schedule_skipped schedule=%s reason=%s", schedule.id, reason)


async def _held_back(db: AsyncSession, schedule: AgentSchedule, user: User, agent: Agent) -> str | None:
    """What stops a run now: the plan's runs at once, or credits (None: nothing)."""
    from app.core.llm_router import get_concurrent_limit, get_credit_cost, get_provider, select_model
    from app.models.user_api_key import UserApiKey
    org = None
    if agent.org_id:
        org = (await db.execute(select(Organization).where(
            Organization.id == agent.org_id, Organization.is_active.is_(True)))).scalar_one_or_none()
    tier = org.tier if org else user.tier
    active = (await db.execute(select(func.count()).select_from(Run).where(
        Run.user_id == schedule.user_id, Run.status.in_(RunStatus.COUNTED)))).scalar() or 0
    if active >= get_concurrent_limit(tier):
        return SKIP_CONCURRENCY
    # With the user's own key for the agent's provider, credits don't matter.
    model = select_model(tier, agent.model_preference, schedule.task_description)
    byok = (await db.execute(select(UserApiKey.id).where(
        UserApiKey.user_id == schedule.user_id, UserApiKey.provider == get_provider(model),
        UserApiKey.is_active.is_(True)).limit(1))).scalar_one_or_none()
    if byok is None and ((org.credits if org else user.credits) or 0) < get_credit_cost(model):
        return SKIP_CREDITS
    return None


async def _still_running(db: AsyncSession, schedule_id: str) -> bool:
    return (await db.execute(select(exists().where(
        Run.schedule_id == schedule_id, Run.status.in_(RunStatus.ACTIVE))))).scalar()


async def process_due() -> int:
    """Hand out the schedules that are due, in batches. Returns how many runs were made."""
    redis_conn = await tasks.infra._get_redis()
    if not await redis_conn.set("lock:process_due_schedules", "1", nx=True, ex=120):
        logger.debug("process_due_schedules lock held by another worker, skipping")
        return 0
    now = datetime.now(timezone.utc)
    started = time.monotonic()
    made: list[str] = []
    seen: set[str] = set()
    while time.monotonic() - started < TICK_BUDGET_SECONDS:
        batch: list[str] = []
        async with _session() as db:
            rows = (await db.execute(
                select(AgentSchedule, User, Agent)
                .join(User, AgentSchedule.user_id == User.id)
                .join(Agent, AgentSchedule.agent_id == Agent.id)
                .where(AgentSchedule.is_active.is_(True), AgentSchedule.next_run_at <= now,
                       User.is_active.is_(True), Agent.is_active.is_(True),
                       AgentSchedule.id.not_in(seen) if seen else true())
                .order_by(AgentSchedule.next_run_at)
                .limit(BATCH)
                .with_for_update(of=AgentSchedule, skip_locked=True)
            )).all()
            if not rows:
                break
            logger.info("schedules_processing count=%d", len(rows))
            for schedule, user, agent in rows:
                seen.add(schedule.id)
                try:
                    async with db.begin_nested():
                        run_id = await _hand_out(db, schedule, user, agent, now)
                    if run_id:
                        batch.append(run_id)
                except Exception:
                    logger.exception("Failed to process schedule %s", schedule.id)
            await db.commit()
        # Enqueued after the commit, with no transaction held.
        for run_id in batch:
            try:
                await asyncio.to_thread(tasks.run_agent_task.delay, run_id)
            except Exception:
                # The run stays pending; stale-run recovery enqueues it.
                logger.warning("schedule_enqueue_failed run=%s", run_id, exc_info=True)
        made += batch
        if len(rows) < BATCH:
            break
    return len(made)


async def _hand_out(db: AsyncSession, schedule: AgentSchedule, user: User, agent: Agent,
                    now: datetime) -> str | None:
    """One due schedule: a run, a skip or a pause. The caller commits."""
    if not await can_run_unattended(db, schedule.user_id, agent):
        _pause(schedule, PAUSED_ACCESS, "You no longer have access to this agent.")
        _notify(db, schedule, agent, f"Schedule '{_label(schedule, agent.name)}' paused",
                "It stopped because you no longer have access to the agent.")
        await _note_paused(db, schedule, agent, "its maker no longer has access to the agent")
        logger.info("schedule_paused_access schedule=%s user=%s", schedule.id, schedule.user_id)
        return None
    late = now - schedule.next_run_at
    allowed = late_allowed(schedule)
    if late > allowed:
        _skip(db, schedule, agent, SKIP_LATE, now)
        return None
    if await _still_running(db, schedule.id):
        _skip(db, schedule, agent, SKIP_RUNNING, now)
        return None
    held = await _held_back(db, schedule, user, agent)
    if held == SKIP_CONCURRENCY and late + TICK <= allowed:
        return None  # a run may end within a minute: tried again on the next tick
    if held:
        _skip(db, schedule, agent, held, now)
        return None

    # Claim it: of two ticks, one advances it.
    claimed = (await db.execute(
        update(AgentSchedule)
        .where(AgentSchedule.id == schedule.id, AgentSchedule.next_run_at <= now)
        .values(next_run_at=next_run_after(schedule.cron_expression, schedule.timezone, now),
                last_run_at=now, total_runs=AgentSchedule.total_runs + 1, skip_notified=False)
        .returning(AgentSchedule.id))).scalar_one_or_none()
    if claimed is None:
        return None
    task = render_task(schedule.task_description, schedule.timezone, now, await last_success_at(db, schedule.id))
    run = Run(agent_id=schedule.agent_id, user_id=schedule.user_id, task=task,
              status=RunStatus.PENDING, schedule_id=schedule.id)
    db.add(run)
    await db.flush()
    logger.info("Scheduled run created: schedule=%s agent=%s run=%s", schedule.id, schedule.agent_id, run.id)
    return run.id


# ── When a run of a schedule ends ────────────────────────────


def _notify(db: AsyncSession, schedule: AgentSchedule, agent: Agent, title: str, body: str) -> None:
    """A schedule paused itself (one notice: it stays paused until resumed)."""
    db.add(Notification(user_id=schedule.user_id, agent_id=agent.id, event="schedule_paused",
                        title=title[:200], body=body[:500]))


async def on_run_ended(run_id: str) -> None:
    """Record how a schedule's run ended; pause the schedule after too many
    failures in a row. Once per run, however often it is called."""
    async with _session() as db:
        run = (await db.execute(select(Run.schedule_id, Run.status, Run.parent_run_id, Run.error_message)
                                .where(Run.id == run_id))).one_or_none()
        if run is None or not run.schedule_id or run.parent_run_id or run.status not in RunStatus.TERMINAL:
            return
        failed = run.status in FAILED
        # Recorded once: only the first call for this run changes the schedule.
        schedule = (await db.execute(
            update(AgentSchedule)
            .where(AgentSchedule.id == run.schedule_id,
                   AgentSchedule.last_run_id.is_distinct_from(run_id))
            .values(last_run_id=run_id, last_status=run.status,
                    consecutive_failures=AgentSchedule.consecutive_failures + 1 if failed else 0)
            .returning(AgentSchedule))).scalar_one_or_none()
        if schedule is None:
            await db.commit()
            return
        deliver = schedule.deliver == "email" and (schedule.deliver_on == "always" or failed)
        if failed and schedule.consecutive_failures >= MAX_FAILURES_IN_A_ROW and schedule.is_active:
            agent = await db.get(Agent, schedule.agent_id)
            reason = (run.error_message or "The runs failed")[:300]
            _pause(schedule, PAUSED_FAILURES, reason)
            await _note_paused(db, schedule, agent, f"{schedule.consecutive_failures} failed runs in a row",
                               failures=schedule.consecutive_failures)
            _notify(db, schedule, agent,
                    f"Schedule '{_label(schedule, agent.name if agent else '')}' paused after "
                    f"{schedule.consecutive_failures} failed runs",
                    f"Last error: {reason.rstrip('. ')}. Fix the cause, then resume it.")
            logger.warning("schedule_paused_failures schedule=%s failures=%d", schedule.id,
                           schedule.consecutive_failures)
        await db.commit()
    if deliver:
        try:
            await asyncio.to_thread(tasks.deliver_schedule_result_task.delay, run_id)
        except Exception:
            logger.warning("schedule_delivery_enqueue_failed run=%s", run_id, exc_info=True)


# ── Sending the result ───────────────────────────────────────

EMAILS_PER_DAY = 100
RESULT_CHARS = 8000


async def deliver_result(run_id: str) -> bool:
    """Email a schedule's run result to the schedule's maker (only them).
    Returns whether an email was sent."""
    from app.config import get_settings
    from app.utils.email import send_email
    settings = get_settings()
    async with _session() as db:
        row = (await db.execute(
            select(Run, AgentSchedule, Agent, User)
            .join(AgentSchedule, AgentSchedule.id == Run.schedule_id)
            .join(Agent, Agent.id == Run.agent_id)
            .join(User, User.id == AgentSchedule.user_id)
            .where(Run.id == run_id))).one_or_none()
    if row is None:
        return False
    run, schedule, agent, user = row
    if (schedule.deliver != "email" or not user.is_active or not agent.is_active or not user.email
            or not getattr(user, "email_notifications", True)):
        return False
    # At most EMAILS_PER_DAY a day per person.
    redis_conn = await tasks.infra._get_redis()
    key = f"schedule_email:{user.id}:{datetime.now(timezone.utc):%Y%m%d}"
    sent = await redis_conn.incr(key)
    if sent == 1:
        await redis_conn.expire(key, 2 * 86400)
    if sent > EMAILS_PER_DAY:
        logger.warning("schedule_email_limit user=%s", user.id)
        return False
    ok = run.status == RunStatus.SUCCESS
    label = _label(schedule, agent.name)
    text = (run.result if ok else run.error_message) or ""
    cut = len(text) > RESULT_CHARS
    link = f"{settings.FRONTEND_URL}/runs/{run.id}"
    subject = f"{(schedule.name or agent.name or 'Schedule')[:80]}: {'done' if ok else 'failed'}"
    html = (
        f"<h2>{html_escape(label)}</h2>"
        f"<p>{html_escape(agent.name or '')} · {'Succeeded' if ok else 'Failed'}</p>"
        f"<div style=\"white-space:pre-wrap;font-family:inherit\">{html_escape(text[:RESULT_CHARS])}</div>"
        + ("<p><em>Shortened — the whole answer is on the run page.</em></p>" if cut else "")
        + f"<p><a href=\"{link}\">Open the run</a></p>"
    )
    await send_email(user.email, subject, html)
    logger.info("schedule_result_emailed schedule=%s run=%s", schedule.id, run.id)
    return True
