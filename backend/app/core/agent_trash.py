"""Deleting an agent, restoring it within 30 days, and purging it after
(docs/AGENTS_UI_PLAN.md §7).

Deleting sets is_active = false, records when and by whom, and pauses its
active schedules (paused_reason "agent_deleted") so none shows "active" while
it can't run. Its memory, sharing, knowledge bases, webhooks, widget and runs
stay; triggers, the widget and MCP / A2A stop answering because the agent
isn't active. Restoring undoes that; the schedules the deletion paused fire
again from their next time — no catch-up for the ones missed.

Purging (30 days on, or "Delete now") removes its memory — what it remembers
about people — and it can't be restored any more. The agent row itself is
never removed: runs reference it (ON DELETE CASCADE).

Restore and purge each claim the agent with one conditional UPDATE, so they
can't both win.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent

logger = logging.getLogger(__name__)

RESTORE_DAYS = 30
PAUSED_DELETED = "agent_deleted"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def restorable_until(deleted_at: datetime) -> datetime:
    return deleted_at + timedelta(days=RESTORE_DAYS)


def in_trash(now: datetime | None = None):
    """SQL: deleted, still restorable (not purged, within 30 days)."""
    now = now or _now()
    return and_(Agent.is_active.is_(False), Agent.deleted_at.is_not(None), Agent.purged_at.is_(None),
                Agent.deleted_at > now - timedelta(days=RESTORE_DAYS))


async def _purge_memory(db: AsyncSession, agent_ids: list[str]) -> None:
    from app.models.agent_memory import AgentMemory
    if agent_ids:
        await db.execute(delete(AgentMemory).where(AgentMemory.agent_id.in_(agent_ids)))


async def delete_agent(db: AsyncSession, agent: Agent, actor_id: str, *, now: bool = False) -> int:
    """Into the trash (or, *now*, purged at once). The caller commits.
    Returns how many of its schedules were paused."""
    from app.models.agent_schedule import AgentSchedule
    moment = _now()
    agent.is_active = False
    agent.deleted_at = moment
    agent.deleted_by = actor_id
    paused = (await db.execute(
        update(AgentSchedule).where(AgentSchedule.agent_id == agent.id, AgentSchedule.is_active.is_(True))
        .values(is_active=False, next_run_at=None, paused_reason=PAUSED_DELETED,
                paused_detail="Its agent was deleted. Restoring the agent turns this schedule back on.")
        .returning(AgentSchedule.id))).scalars().all()
    if now:
        agent.purged_at = moment
        await _purge_memory(db, [agent.id])
    logger.info("agent_deleted agent=%s by=%s now=%s schedules_paused=%d", agent.id, actor_id, now, len(paused))
    return len(paused)


async def restore_agent(db: AsyncSession, agent_id: str) -> dict | None:
    """Out of the trash, if it's still there (None otherwise). The caller
    commits. Returns what came back: {"schedules_resumed": n}."""
    from app.models.agent_schedule import AgentSchedule
    from app.workers.schedule_runner import next_run_after
    claimed = (await db.execute(
        update(Agent).where(Agent.id == agent_id, in_trash())
        .values(is_active=True, deleted_at=None, deleted_by=None)
        .returning(Agent.id))).scalar_one_or_none()
    if claimed is None:
        return None
    schedules = (await db.execute(select(AgentSchedule).where(
        AgentSchedule.agent_id == agent_id, AgentSchedule.paused_reason == PAUSED_DELETED))).scalars().all()
    for s in schedules:
        s.is_active = True
        s.paused_reason = None
        s.paused_detail = None
        # From now on: the times it missed while deleted aren't run.
        s.next_run_at = next_run_after(s.cron_expression, s.timezone or "UTC")
    logger.info("agent_restored agent=%s schedules_resumed=%d", agent_id, len(schedules))
    return {"schedules_resumed": len(schedules)}


async def purge_expired(db: AsyncSession, now: datetime | None = None) -> int:
    """Agents 30 days in the trash: memory removed, no restoring. The caller
    commits. Returns how many."""
    now = now or _now()
    ids = (await db.execute(
        update(Agent).where(Agent.is_active.is_(False), Agent.deleted_at.is_not(None), Agent.purged_at.is_(None),
                            Agent.deleted_at <= now - timedelta(days=RESTORE_DAYS))
        .values(purged_at=now).returning(Agent.id))).scalars().all()
    await _purge_memory(db, list(ids))
    if ids:
        logger.info("agents_purged count=%d", len(ids))
    return len(ids)


async def purge_now(db: AsyncSession, agent_id: str) -> bool:
    """"Delete now" on an agent in the trash: its memory goes, no restoring.
    The caller commits. False when it wasn't in the trash."""
    claimed = (await db.execute(
        update(Agent).where(Agent.id == agent_id, in_trash()).values(purged_at=_now())
        .returning(Agent.id))).scalar_one_or_none()
    if claimed is None:
        return False
    await _purge_memory(db, [agent_id])
    logger.info("agent_purged_now agent=%s", agent_id)
    return True


async def trashed_agent_for(db: AsyncSession, agent_id: str, user_id: str) -> Agent | None:
    """The agent, if it is in the trash and *user_id* would manage it."""
    from app.core.agent_access import Access, access_to
    agent = (await db.execute(select(Agent).where(Agent.id == agent_id, in_trash()))).scalar_one_or_none()
    if agent is None or await access_to(db, user_id, agent, include_deleted=True) < Access.MANAGE:
        return None
    return agent
