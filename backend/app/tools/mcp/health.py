"""Whether an MCP server works, and who hears when it stops (docs/MCP_SERVERS_PLAN.md §7.5).

- A server's state, for every screen: needs_sign_in | error | not_checked |
  tools_changed | connected (``status``).
- Each discovery records it (``checked``); so do a run's calls
  (``record_call``): a server that starts failing at once, one still failing
  at most every few minutes — a busy agent doesn't write on every call.
- Its managers hear when it breaks or needs signing in again: once per state
  and at most once a day (``notify``).
- Servers that agents use are checked every few hours (``check_due``, beat).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, exists, or_, select, update

logger = logging.getLogger(__name__)

DEBOUNCE = timedelta(minutes=5)
NOTIFY_EVERY = timedelta(days=1)
CHECK_EVERY = timedelta(hours=6)
CHECKS_PER_PASS = 20

_SAY = {
    "error": ("{name} stopped working", "Its last check failed: {why}. Agents that use its tools get an error until "
                                        "it works again (MCP Servers → {name})."),
    "needs_sign_in": ("Sign in to {name} again", "Its sign-in stopped working: {why}. Agents that use its tools get "
                                                 "an error until someone signs in again (MCP Servers → {name} → Connection)."),
}


def status(server: Any, changed: int = 0) -> str:
    """What its card and page say first (docs/MCP_SERVERS_PLAN.md §8.2)."""
    if server.needs_sign_in:
        return "needs_sign_in"
    if server.last_error:
        return "error"
    if not server.last_discovered_at:
        return "not_checked"
    if changed:
        return "tools_changed"
    return "connected"


async def managers(db: Any, server: Any) -> list[str]:
    """Who manages it: an organization's owner and admins, or its owner."""
    from app.core.org_scope import MANAGERS
    from app.models.org_member import OrgMember
    if server.org_id:
        return list((await db.execute(select(OrgMember.user_id).where(
            OrgMember.org_id == server.org_id, OrgMember.role.in_(MANAGERS)))).scalars())
    return [server.user_id]


async def tell(db: Any, server: Any, event: str, title: str, body: str) -> None:
    from app.models.notification import Notification
    for user_id in await managers(db, server):
        db.add(Notification(user_id=user_id, event=event, title=title[:200], body=body[:500],
                            link=f"/mcp-servers/{server.id}"))


async def notify(db: Any, server: Any, state: str, why: str) -> None:
    """Tell its managers it broke (error) or needs signing in again — once
    for each state, and again at most once a day. The caller commits."""
    now = datetime.now(timezone.utc)
    if state not in _SAY:
        return
    if server.notified_status == state and server.notified_at and now - server.notified_at < NOTIFY_EVERY:
        return
    name = server.name[:80]
    title, body = _SAY[state]
    await tell(db, server, f"mcp_server_{state}", title.format(name=name),
               body.format(name=name, why=why[:200].rstrip(".")))
    server.notified_status, server.notified_at = state, now


def checked(server: Any, error: str | None) -> None:
    """A check's outcome on the server (the caller notifies and commits)."""
    now = datetime.now(timezone.utc)
    server.last_checked_at = now
    server.last_error = error[:500] if error else None
    if error is None:
        server.last_ok_at = now
        server.notified_status = None  # the next failure is news again


async def needs_sign_in(db: Any, server: Any, why: str) -> None:
    """Its OAuth sign-in stopped working. The caller commits."""
    server.needs_sign_in = True
    checked(server, f"{why} — sign in again")
    await notify(db, server, "needs_sign_in", why)


async def record_call(server_id: str, error: str | None, had_error: bool) -> None:
    """A run's call to the server, on its health: a failure at most once every
    DEBOUNCE; a success only when it was failing. Never raises."""
    from app.core.database import AsyncSessionFactory
    from app.models.mcp_server import McpServer
    now = datetime.now(timezone.utc)
    try:
        async with AsyncSessionFactory() as db:
            if error is None:
                if had_error:
                    await db.execute(update(McpServer).where(McpServer.id == server_id, McpServer.last_error.is_not(None),
                                                             McpServer.needs_sign_in.is_(False))
                                     .values(last_error=None, last_checked_at=now, last_ok_at=now, notified_status=None))
                    await db.commit()
                return
            # Working until now: news at once. Already failing: rewritten at most every DEBOUNCE.
            server = (await db.execute(select(McpServer).where(
                McpServer.id == server_id,
                or_(McpServer.last_error.is_(None), McpServer.last_checked_at.is_(None),
                    McpServer.last_checked_at < now - DEBOUNCE))
                .with_for_update(skip_locked=True))).scalar_one_or_none()
            if server is None:
                return
            checked(server, error)
            await notify(db, server, "needs_sign_in" if server.needs_sign_in else "error", error)
            await db.commit()
    except Exception:
        logger.warning("mcp_health_record_failed server=%s", server_id, exc_info=True)


async def check_due(limit: int = CHECKS_PER_PASS) -> int:
    """Check the servers agents use that weren't checked for CHECK_EVERY
    (beat). Each is a discovery: tools, state, and who hears. Returns how many."""
    from app.core.database import AsyncSessionFactory
    from app.models.agent import Agent
    from app.models.mcp_server import McpServer, McpServerTool
    from app.tools.mcp import discovery
    now = datetime.now(timezone.utc)
    used = exists().where(
        McpServerTool.server_id == McpServer.id, McpServerTool.state == "approved", McpServerTool.is_enabled.is_(True),
        exists().where(and_(Agent.is_active.is_(True), Agent.tools.has_key(McpServerTool.call_name))))
    async with AsyncSessionFactory() as db:
        ids = list((await db.execute(
            select(McpServer.id).where(
                McpServer.is_active.is_(True), used,
                or_(McpServer.last_checked_at.is_(None), McpServer.last_checked_at < now - CHECK_EVERY))
            .order_by(McpServer.last_checked_at.asc().nulls_first()).limit(limit))).scalars())
    for server_id in ids:
        try:
            async with AsyncSessionFactory() as db:
                server = await db.get(McpServer, server_id)
                if server is not None and server.is_active:
                    await discovery.discover(db, server)
        except Exception:
            logger.warning("mcp_health_check_failed server=%s", server_id, exc_info=True)
    return len(ids)
