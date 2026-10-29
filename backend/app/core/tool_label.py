"""A tool's name as people read it, for approval notifications (the bell and
Web Push): "Web Browser" for ``browser``, "create_ticket · Helpdesk (MCP)"
for ``mcp_ab12cd_create_ticket`` — as GET /tools shows them. A custom tool
keeps its name: the same name can be another space's tool, so its display
name isn't looked up here. Never the call's input — a push can show on a
locked screen (docs/APPROVAL_CARD_PLAN.md Q3)."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.mcp_server import McpServer, McpServerTool
from app.models.tool import Tool
from app.tools.mcp.naming import is_mcp_name

logger = logging.getLogger(__name__)


async def tool_label(db: AsyncSession, name: str) -> str:
    try:
        if is_mcp_name(name):
            row = (await db.execute(
                select(McpServerTool.name, McpServer.name)
                .join(McpServer, McpServer.id == McpServerTool.server_id)
                .where(McpServerTool.call_name == name)
                .limit(1)
            )).first()
            return f"{row[0]} · {row[1]} (MCP)" if row else name
        label = (await db.execute(select(Tool.display_name).where(Tool.name == name))).scalar_one_or_none()
        return label or name
    except SQLAlchemyError:
        # A label is a nicety; the notification goes out with the raw name.
        logger.warning("tool_label_failed name=%s", name, exc_info=True)
        return name
