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
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.types import Text

from app.models.agent import Agent
from app.models.mcp_server import McpServer, McpServerTool
from app.tools import usage as shared

logger = logging.getLogger(__name__)

MAX_DETACH = shared.MAX_DETACH
STATS_DAYS = shared.STATS_DAYS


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
    # Correlated to the server of the row (without it the subquery read every
    # server's tools, and any agent with any MCP tool counted for all of them).
    names = select(func.cast(func.array_agg(McpServerTool.call_name), ARRAY(Text))).where(
        McpServerTool.server_id == McpServer.id).correlate(McpServer).scalar_subquery()
    scope = and_(
        Agent.is_active.is_(True),
        func.coalesce(Agent.org_id, "") == func.coalesce(McpServer.org_id, ""),
        (McpServer.org_id.is_not(None)) | (Agent.user_id == McpServer.user_id))
    return (select(func.count()).select_from(Agent)
            .where(scope, Agent.tools.has_any(names)).correlate(McpServer).scalar_subquery())


async def stats(db: AsyncSession, names: list[str], agent_ids: list[str]) -> dict[str, dict[str, Any]]:
    return await shared.stats(db, names, agent_ids)


async def detach_all(db: AsyncSession, server: McpServer, actor_id: str) -> int:
    """Before *server* is deleted: take its tools out of every agent that has
    them (tools/usage.detach). The caller commits."""
    names = set(await call_names(db, server.id))
    agents = await agents_using(db, server)
    count = await shared.detach(db, agents, names, actor_id, event="mcp_tools_removed",
                                title=f"MCP server “{server.name[:80]}” was deleted")
    logger.info("mcp_server_detached server=%s agents=%d", server.id, count)
    return count
