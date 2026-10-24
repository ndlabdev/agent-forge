"""Who uses a tool, how it does, and taking it out of agents — shared by MCP
servers (tools/mcp/usage.py) and custom tools (api/v1/custom_tools.py).

"Using" a tool is having its name in ``agents.tools`` (a GIN index).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.notification import Notification

logger = logging.getLogger(__name__)

STATS_DAYS = 30
MAX_DETACH = 500


async def stats(db: AsyncSession, names: list[str], agent_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Per tool name, over STATS_DAYS of these agents' runs: calls, errors,
    median duration (ms). From the runs' own records (runs.steps)."""
    if not names or not agent_ids:
        return {}
    since = datetime.now(timezone.utc) - timedelta(days=STATS_DAYS)
    rows = (await db.execute(text("""
        SELECT tc->>'name' AS name, count(*) AS calls,
               count(*) FILTER (WHERE (tc->>'is_error')::boolean) AS errors,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY (tc->>'duration_ms')::float) AS median_ms
        FROM runs r
        CROSS JOIN LATERAL jsonb_array_elements(
            CASE WHEN jsonb_typeof(r.steps) = 'array' THEN r.steps ELSE '[]'::jsonb END) s
        CROSS JOIN LATERAL jsonb_array_elements(
            CASE WHEN jsonb_typeof(s->'tool_calls') = 'array' THEN s->'tool_calls' ELSE '[]'::jsonb END) tc
        WHERE r.agent_id = ANY(:agents) AND r.created_at >= :since AND tc->>'name' = ANY(:names)
        GROUP BY 1
    """), {"agents": agent_ids, "since": since, "names": names})).all()
    return {r.name: {"calls": r.calls, "errors": r.errors,
                     "median_ms": round(r.median_ms) if r.median_ms is not None else None} for r in rows}


async def detach(db: AsyncSession, agents: list[Agent], names: set[str], actor_id: str, *,
                 event: str, title: str) -> int:
    """Take *names* out of *agents* (and out of what they ask before) — each
    change kept in the agent's History — and tell their managers (not
    *actor_id*). The caller commits."""
    from html import escape

    from app.core import agent_history
    from app.core.agent_access import managers_of_many
    managers = await managers_of_many(db, agents)
    for agent in agents:
        await agent_history.lock(db, agent)
        kept = [t for t in agent.tools or [] if t not in names]
        if kept == list(agent.tools or []):
            continue  # changed meanwhile
        await agent_history.keep_current(db, agent)
        removed = [t for t in agent.tools or [] if t in names]
        agent.tools = kept
        config = agent.approval_config
        if config and config.get("tools"):
            left = [t for t in config["tools"] if t not in names]
            agent.approval_config = {**config, "tools": left, "enabled": bool(config.get("enabled")) and bool(left)}
        for user_id in managers.get(agent.id, []):
            if user_id == actor_id:
                continue
            db.add(Notification(
                user_id=user_id, agent_id=agent.id, event=event, title=title[:200],
                body=(f"{escape(agent.name[:80])} lost {len(removed)} of its tools. "
                      "The agent's History has the change.")[:500]))
    return len(agents)
