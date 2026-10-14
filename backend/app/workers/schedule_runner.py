"""Run agents on their schedules.

Every minute `process_due` hands out the schedules that are due: each becomes
an ordinary run (`runs.schedule_id`), claimed atomically so two ticks never
make two runs. When a run of a schedule ends, `on_run_ended` records how it
went; a schedule that fails MAX_FAILURES_IN_A_ROW times in a row pauses itself
and says why, once.

A schedule runs only while the person who made it may still use its agent
(`can_use_agent`): someone who left the organization, or lost the agent, no
longer runs it on the organization's credits.
"""

from __future__ import annotations

import asyncio
import logging
import zoneinfo
from datetime import datetime, timezone
from html import escape as html_escape
from typing import Any

from croniter import croniter
from sqlalchemy import and_, exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_schedule import AgentSchedule
from app.models.notification import Notification
from app.models.org_member import OrgMember
from app.models.organization import Organization
from app.models.run import Run, RunStatus
from app.models.user import User
from app.workers import tasks

logger = logging.getLogger(__name__)

MAX_FAILURES_IN_A_ROW = 5
FAILED = frozenset({RunStatus.ERROR, RunStatus.TIMEOUT})

PAUSED_FAILURES, PAUSED_ACCESS = "failures", "access_lost"
SKIP_CREDITS, SKIP_CONCURRENCY, SKIP_RUNNING, SKIP_LATE = "credits", "concurrency", "still_running", "late"


def _session() -> Any:
    return tasks._get_session_factory()()


def next_run_after(cron_expression: str, tz_name: str, after: datetime | None = None) -> datetime:
    """The next time the schedule fires after *after* (now), in UTC."""
    tz = zoneinfo.ZoneInfo(tz_name)
    start = (after or datetime.now(timezone.utc)).astimezone(tz)
    return croniter(cron_expression, start).get_next(datetime).astimezone(timezone.utc)


# ── Who may run it ───────────────────────────────────────────


async def can_use_agent(db: AsyncSession, user_id: str, agent: Agent) -> bool:
    """Whether *user_id* may still run *agent*: their own personal agent, or an
    agent of an organization they are still in (its owner, or assigned to it,
    or the one who made it). The organization must be active."""
    if not agent.org_id:
        return agent.user_id == user_id
    from app.models.agent_assignment import AgentAssignment
    member = (await db.execute(
        select(OrgMember.role).join(Organization, Organization.id == OrgMember.org_id).where(
            OrgMember.org_id == agent.org_id, OrgMember.user_id == user_id,
            Organization.is_active.is_(True)))).scalar_one_or_none()
    if member is None:
        return False
    if member == "owner" or agent.user_id == user_id:
        return True
    return (await db.execute(select(exists().where(
        AgentAssignment.agent_id == agent.id, AgentAssignment.user_id == user_id,
        AgentAssignment.org_id == agent.org_id)))).scalar()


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


def _label(schedule: AgentSchedule, agent_name: str) -> str:
    # Notification text can reach an email digest: names are escaped.
    return html_escape((schedule.name or agent_name or "schedule")[:80])


# ── Handing out due schedules ────────────────────────────────


async def _skip(db: AsyncSession, schedule: AgentSchedule, reason: str, now: datetime) -> None:
    """It came due and won't run this time: record why and move on to the next time."""
    schedule.next_run_at = next_run_after(schedule.cron_expression, schedule.timezone, now)
    schedule.skipped_count = (schedule.skipped_count or 0) + 1
    schedule.last_skipped_at = now
    schedule.last_skip_reason = reason


async def _still_running(db: AsyncSession, schedule_id: str) -> bool:
    return (await db.execute(select(exists().where(
        Run.schedule_id == schedule_id, Run.status.in_(RunStatus.ACTIVE))))).scalar()


async def process_due() -> int:
    """Hand out the schedules that are due. Returns how many runs were made."""
    redis_conn = await tasks._get_redis()
    if not await redis_conn.set("lock:process_due_schedules", "1", nx=True, ex=120):
        logger.debug("process_due_schedules lock held by another worker, skipping")
        return 0
    now = datetime.now(timezone.utc)
    made: list[str] = []
    async with _session() as db:
        rows = (await db.execute(
            select(AgentSchedule, User, Agent)
            .join(User, AgentSchedule.user_id == User.id)
            .join(Agent, AgentSchedule.agent_id == Agent.id)
            .where(AgentSchedule.is_active.is_(True), AgentSchedule.next_run_at <= now,
                   User.is_active.is_(True), Agent.is_active.is_(True))
            .order_by(AgentSchedule.next_run_at)
            .with_for_update(of=AgentSchedule, skip_locked=True)
        )).all()
        if rows:
            logger.info("schedules_processing count=%d", len(rows))
        for schedule, user, agent in rows:
            try:
                run_id = await _hand_out(db, schedule, user, agent, now)
                await db.commit()
                if run_id:
                    made.append(run_id)
            except Exception:
                await db.rollback()
                logger.exception("Failed to process schedule %s", schedule.id)
    # Enqueued after the commit, with no transaction held.
    for run_id in made:
        try:
            await asyncio.to_thread(tasks.run_agent_task.delay, run_id)
        except Exception:
            # The run stays pending; stale-run recovery enqueues it.
            logger.warning("schedule_enqueue_failed run=%s", run_id, exc_info=True)
    return len(made)


async def _hand_out(db: AsyncSession, schedule: AgentSchedule, user: User, agent: Agent,
                    now: datetime) -> str | None:
    """One due schedule: a run, a skip or a pause. The caller commits."""
    if not await can_use_agent(db, schedule.user_id, agent):
        _pause(schedule, PAUSED_ACCESS, "You no longer have access to this agent.")
        _notify(db, schedule, agent, f"Schedule '{_label(schedule, agent.name)}' paused",
                "It stopped because you no longer have access to the agent.")
        logger.info("schedule_paused_access schedule=%s user=%s", schedule.id, schedule.user_id)
        return None
    if await _still_running(db, schedule.id):
        await _skip(db, schedule, SKIP_RUNNING, now)
        return None
    if not await tasks._can_schedule_run(db, schedule, user, agent):
        return None  # tried again on the next tick

    # Claim it: of two ticks, one advances it.
    claimed = (await db.execute(
        update(AgentSchedule)
        .where(AgentSchedule.id == schedule.id, AgentSchedule.next_run_at <= now)
        .values(next_run_at=next_run_after(schedule.cron_expression, schedule.timezone, now),
                last_run_at=now, total_runs=AgentSchedule.total_runs + 1)
        .returning(AgentSchedule.id))).scalar_one_or_none()
    if claimed is None:
        return None
    run = Run(agent_id=schedule.agent_id, user_id=schedule.user_id, task=schedule.task_description,
              status=RunStatus.PENDING, schedule_id=schedule.id)
    db.add(run)
    await db.flush()
    logger.info("Scheduled run created: schedule=%s agent=%s run=%s", schedule.id, schedule.agent_id, run.id)
    return run.id


# ── When a run of a schedule ends ────────────────────────────


def _notify(db: AsyncSession, schedule: AgentSchedule, agent: Agent, title: str, body: str) -> None:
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
        if failed and schedule.consecutive_failures >= MAX_FAILURES_IN_A_ROW and schedule.is_active:
            agent = await db.get(Agent, schedule.agent_id)
            reason = html_escape((run.error_message or "The runs failed")[:300])
            _pause(schedule, PAUSED_FAILURES, reason)
            _notify(db, schedule, agent,
                    f"Schedule '{_label(schedule, agent.name if agent else '')}' paused after "
                    f"{schedule.consecutive_failures} failed runs",
                    f"Last error: {reason}. Fix the cause, then resume it.")
            logger.warning("schedule_paused_failures schedule=%s failures=%d", schedule.id,
                           schedule.consecutive_failures)
        await db.commit()
