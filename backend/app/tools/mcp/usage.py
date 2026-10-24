"""Which agents use a server's tools, how the tools do, and deleting a server
that agents use (docs/MCP_SERVERS_PLAN.md §7.6).

A server's tools reach the agents of its scope only (core/org_scope): a
personal server its owner's personal agents, an organization's server the
organization's agents. "Using" a server is having one of its tools' names
(``mcp_<handle>_<tool>``) in ``agents.tools`` — whatever state the tool is in,
so a tool that stopped working still shows who loses it.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Any

from sqlalchemy import and_, func, select, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.types import Text

from app.models.agent import Agent
from app.models.mcp_server import McpServer, McpServerTool
from app.models.notification import Notification

logger = logging.getLogger(__name__)

MAX_DETACH = 500
STATS_DAYS = 30


def in_scope(server: McpServer) -> Any:
    """SQL condition on Agent: the live agents that can use *server*'s tools."""
    if server.org_id:
        return and_(Agent.is_active.is_(True), Agent.org_id == server.org_id)
    return and_(Agent.is_active.is_(True), Agent.user_id == server.user_id, Agent.org_id.is_(None))


async def call_names(db: AsyncSession, server_id: str) -> list[str]:
    return list((await db.execute(select(McpServerTool.call_name).where(
        McpServerTool.server_id == server_id))).scalars())


def _uses(names: list[str]) -> Any:
    return Agent.tools.has_any(func.cast(names, ARRAY(Text)))


async def agents_using(db: AsyncSession, server: McpServer, *, extra: Any = None, limit: int = MAX_DETACH) -> list[Agent]:
    names = await call_names(db, server.id)
    if not names:
        return []
    query = select(Agent).where(in_scope(server), _uses(names))
    if extra is not None:
        query = query.where(extra)
    return list((await db.execute(query.order_by(Agent.name).limit(limit))).scalars())


async def count_using(db: AsyncSession, server: McpServer) -> int:
    names = await call_names(db, server.id)
    if not names:
        return 0
    return (await db.execute(select(func.count()).select_from(Agent).where(in_scope(server), _uses(names)))).scalar_one()


def used_by_column() -> Any:
    """Correlated count, per server row of a list: the live agents of its
    scope that have one of its tools (agents.tools has a GIN index)."""
    names = select(func.cast(func.array_agg(McpServerTool.call_name), ARRAY(Text))).where(
        McpServerTool.server_id == McpServer.id).scalar_subquery()
    scope = and_(
        Agent.is_active.is_(True),
        func.coalesce(Agent.org_id, "") == func.coalesce(McpServer.org_id, ""),
        (McpServer.org_id.is_not(None)) | (Agent.user_id == McpServer.user_id))
    return (select(func.count()).select_from(Agent)
            .where(scope, Agent.tools.has_any(names)).correlate(McpServer).scalar_subquery())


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


async def detach_all(db: AsyncSession, server: McpServer, actor_id: str) -> int:
    """Before *server* is deleted: take its tools out of every agent that has
    them (each change kept in the agent's History), and tell those agents'
    managers (not *actor_id*). The caller commits."""
    from app.core import agent_history
    from app.core.agent_access import managers_of_many
    names = set(await call_names(db, server.id))
    agents = await agents_using(db, server)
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
                user_id=user_id, agent_id=agent.id, event="mcp_tools_removed",
                title=f"MCP server “{escape(server.name[:80])}” was deleted"[:200],
                body=(f"{escape(agent.name[:80])} lost {len(removed)} of its tools. "
                      "The agent's History has the change.")[:500]))
    logger.info("mcp_server_detached server=%s agents=%d", server.id, len(agents))
    return len(agents)
