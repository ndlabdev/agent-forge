"""Keeping an agent's earlier settings (agent_versions).

Every writer — an edit, a restore, an applied optimization — goes through
here, so that two of them at once can't both save "version N" (the pair
(agent_id, version) is unique).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_version import AgentVersion
from app.utils.query_helpers import VERSIONED_FIELDS


async def lock(db: AsyncSession, agent: Agent) -> None:
    """Hold the agent's row until the transaction ends, and read it again:
    another save may have finished while this request was being checked."""
    await db.execute(select(Agent.id).where(Agent.id == agent.id).with_for_update())
    await db.refresh(agent)


def same(old: Any, new: Any) -> bool:
    if isinstance(old, bool) or isinstance(new, bool):
        return old == new
    if isinstance(old, (Decimal, float)) or isinstance(new, (Decimal, float)):
        try:
            return abs(float(old) - float(new)) < 1e-9
        except (TypeError, ValueError):
            return False
    # "No steps" is NULL in one place and an empty list in another.
    return (old or None) == (new or None)


def changed(agent: Agent, values: dict[str, Any]) -> dict[str, Any]:
    """The versioned fields among *values* that differ from what the agent has."""
    return {k: v for k, v in values.items() if k in VERSIONED_FIELDS and not same(getattr(agent, k), v)}


def keep_current(db: AsyncSession, agent: Agent) -> None:
    """Save what the agent is now as a version, and move it to the next one.
    Call with the row locked (see lock)."""
    db.add(AgentVersion(agent_id=agent.id, version=agent.version,
                        **{f: getattr(agent, f) for f in VERSIONED_FIELDS}))
    agent.version += 1
