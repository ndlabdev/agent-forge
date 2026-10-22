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
    errors: list[str] = field(default_factory=list)
    transport: str | None = None
    protocol_version: str | None = None


async def list_remote(server_url: str, headers: dict[str, str], transport: str | None,
                      timeout: float = DISCOVER_TIMEOUT) -> tuple[list[Any], str, str | None]:
    """(tools, transport, protocol version) of a server. Raises McpConnectError."""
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
            return tools[:MAX_TOOLS], conn.transport, conn.protocol_version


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
        headers = await mcp_headers.build_async(server)
        remote, transport, version = await list_remote(server.url, headers, server.transport)
    except McpConnectError as exc:
        report.errors.append(exc.message)
        server.last_error = exc.message[:500]
        await db.commit()
        logger.warning("mcp_discover_failed server=%s reason=%s", server.id, exc.reason)
        return report
    except TimeoutError:
        report.errors.append("The server didn't answer in time")
        server.last_error = report.errors[0]
        await db.commit()
        return report

    report.tools_found = len(remote)
    report.transport, report.protocol_version = transport, version
    existing = {t.name: t for t in (await db.execute(
        select(McpServerTool).where(McpServerTool.server_id == server.id))).scalars()}
    seen: set[str] = set()
    for tool in remote:
        name = (tool.name or "")[:200]
        if not name or name in seen:
            continue
        seen.add(name)
        description = (tool.description or "")[:MAX_DESCRIPTION] or None
        row = existing.get(name)
        if row is None:
            db.add(McpServerTool(server_id=server.id, name=name, call_name=call_name(server.handle, name),
                                 description=description, input_schema=_schema(tool)))
            report.tools_added += 1
        else:
            row.description, row.input_schema = description, _schema(tool)
    for name, row in existing.items():
        if name not in seen:
            await db.delete(row)
            report.tools_removed += 1
    server.transport, server.protocol_version = transport, version
    server.last_discovered_at = datetime.now(timezone.utc)
    server.last_error = None
    await db.commit()
    return report
