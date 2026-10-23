"""Reading a server's tools and keeping ours in step with them.

One connection: ``tools/list`` (every page, up to MAX_TOOLS), then the rows
for this server are added, updated or removed. What the server was found to
speak (transport, protocol version) is remembered on it, so later calls go
straight to it. A failure is kept on the server (``last_error``), cleaned of
anything internal.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import anyio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.mcp_server import McpServer, McpServerTool
from app.tools.mcp import headers as mcp_headers
from app.tools.mcp import health, trust
from app.tools.mcp.connection import McpConnectError, connect
from app.tools.mcp.naming import call_name

logger = logging.getLogger(__name__)

MAX_TOOLS = 500
MAX_PAGES = 20
# Bounds on what a server can put in our database (and later in a prompt).
MAX_DESCRIPTION = 10_000
MAX_SCHEMA_BYTES = 64 * 1024
DISCOVER_TIMEOUT = 60.0


@dataclass
class DiscoverReport:
    tools_found: int = 0
    tools_added: int = 0
    tools_removed: int = 0
    # Approved tools whose definition differs now: held back until reviewed.
    tools_changed: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    transport: str | None = None
    protocol_version: str | None = None


@dataclass
class Remote:
    tools: list[Any]
    transport: str
    protocol_version: str | None
    # What it calls itself (untrusted): only a suggested name for it.
    server_name: str | None = None


async def list_remote(server_url: str, headers: dict[str, str], transport: str | None,
                      timeout: float = DISCOVER_TIMEOUT) -> Remote:
    """A server's tools and what it speaks. Raises McpConnectError, TimeoutError."""
    tools: list[Any] = []
    with anyio.fail_after(timeout):
        async with connect(server_url, headers, transport=transport) as conn:
            cursor = None
            for _ in range(MAX_PAGES):
                page = await conn.client.list_tools(cursor=cursor)
                tools.extend(page.tools)
                cursor = page.next_cursor
                if not cursor or len(tools) >= MAX_TOOLS:
                    break
            info = getattr(conn.client, "server_info", None)
            name = (getattr(info, "title", None) or getattr(info, "name", None)) if info else None
            return Remote(tools[:MAX_TOOLS], conn.transport, conn.protocol_version,
                          name[:100] if isinstance(name, str) else None)


def definitions(tools: list[Any]) -> dict[str, dict]:
    """Each tool's definition, by name, bounded as it is stored — so a
    definition checked before a server is saved hashes as it will after."""
    defs: dict[str, dict] = {}
    for tool in tools:
        name = (tool.name or "")[:200]
        if name and name not in defs:
            d = trust.definition(tool)
            d["name"], d["description"] = name, (d["description"] or "")[:MAX_DESCRIPTION]
            d["title"] = d["title"][:200] if d["title"] else None
            d["input_schema"] = _schema(tool)
            if d["output_schema"] and len(json.dumps(d["output_schema"])) > MAX_SCHEMA_BYTES:
                d["output_schema"] = None
            defs[name] = d
    return defs


async def _tell_managers(db: AsyncSession, server: McpServer, changed: list[str]) -> None:
    """Who manages the server hears that tools changed and are held back."""
    from html import escape
    names = ", ".join(changed[:5]) + (f" and {len(changed) - 5} more" if len(changed) > 5 else "")
    await health.tell(
        db, server, "mcp_tools_changed", f"Tools changed on {escape(server.name[:80])}",
        f"{escape(names)} changed since you approved {'them' if len(changed) > 1 else 'it'}. "
        "They're held back from your agents until you review them (MCP Servers → Tools).")


async def _list(server: McpServer) -> Remote:
    """The server's tools, with the headers it gets now. An OAuth server that
    refuses its token gets one refreshed, once."""
    try:
        return await list_remote(server.url, await mcp_headers.build_async(server), server.transport)
    except McpConnectError as exc:
        if exc.reason != "auth" or server.auth_type != "oauth":
            raise
    from app.tools.mcp import oauth
    headers = await mcp_headers.build_async(server)
    headers["Authorization"] = await oauth.refresh(server.id, force=True)
    return await list_remote(server.url, headers, server.transport)


def _schema(tool: Any) -> dict:
    schema = tool.input_schema if isinstance(tool.input_schema, dict) else {}
    if len(json.dumps(schema)) > MAX_SCHEMA_BYTES:
        # Too big to hand a model: kept as "any object", the tool still works.
        return {"type": "object"}
    return schema


async def discover(db: AsyncSession, server: McpServer) -> DiscoverReport:
    """Sync *server*'s tools. Commits."""
    report = DiscoverReport()
    try:
        remote = await _list(server)
    except (McpConnectError, TimeoutError) as exc:
        message = exc.message if isinstance(exc, McpConnectError) else "The server didn't answer in time"
        reason = exc.reason if isinstance(exc, McpConnectError) else "timeout"
        report.errors.append(message)
        await db.refresh(server)  # a refresh may have marked it as needing a sign-in
        health.checked(server, message)
        await health.notify(db, server, "needs_sign_in" if server.needs_sign_in else "error", message)
        await db.commit()
        logger.warning("mcp_discover_failed server=%s reason=%s", server.id, reason)
        return report

    report.tools_found = len(remote.tools)
    report.transport, report.protocol_version = remote.transport, remote.protocol_version
    existing = {t.name: t for t in (await db.execute(
        select(McpServerTool).where(McpServerTool.server_id == server.id))).scalars()}
    defs = definitions(remote.tools)
    names = set(defs)
    for name, d in defs.items():
        h = trust.definition_hash(d)
        row = existing.get(name)
        if row is None:
            # New: off until someone looks at it and turns it on.
            row = McpServerTool(server_id=server.id, name=name, call_name=call_name(server.handle, name),
                                state="new", is_enabled=False)
            db.add(row)
            report.tools_added += 1
        elif row.state == "approved" and row.approved_hash is None:
            row.approved_hash, row.approved_def = h, d  # discovered before trust: pinned as it is now
        elif row.state in ("approved", "changed", "gone"):
            if row.approved_hash is None:
                row.state = "new"
            elif h == row.approved_hash:
                row.state = "approved"
            else:
                if row.state != "changed":
                    report.tools_changed.append(name)
                row.state = "changed"
        row.description = d["description"] or None
        row.title = d["title"]
        row.input_schema, row.output_schema, row.annotations = d["input_schema"], d["output_schema"], d["annotations"]
        row.current_hash = h
        row.flags = trust.flags(d, names)
    for name, row in existing.items():
        if name not in defs and row.state != "gone":
            # Kept (not deleted): an agent that has it shows it unavailable.
            row.state = "gone"
            report.tools_removed += 1
    if report.tools_changed:
        await _tell_managers(db, server, report.tools_changed)
    server.transport, server.protocol_version = remote.transport, remote.protocol_version
    server.last_discovered_at = datetime.now(timezone.utc)
    health.checked(server, None)
    await db.commit()
    return report
