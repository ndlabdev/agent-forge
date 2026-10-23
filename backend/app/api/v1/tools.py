"""Public tool listing endpoint for agent creation UI."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_org, get_current_user
from app.core.database import get_db
from app.models.custom_tool import CustomTool
from app.models.mcp_server import McpServer, McpServerTool
from app.tools.mcp import trust as mcp_trust
from app.models.tool import Tool
from app.models.user import User
from app.schemas.tool import ToolOut
from app.core import org_scope

router = APIRouter()


@router.get("")
async def list_active_tools(
    org_id: str | None = Query(default=None, max_length=50, description=(
        "Whose tools besides yours: this organization's (you must be in it) — the one an agent being "
        "edited belongs to. Default: the organization selected in the app.")),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return all active tools (built-in + user's custom) for the agent creation/edit UI."""
    # Built-in tools
    result = await db.execute(
        select(
            Tool.name,
            Tool.display_name,
            Tool.description,
            Tool.input_schema,
            Tool.category,
        )
        .where(Tool.is_active.is_(True))
        .order_by(Tool.category, Tool.sort_order)
        .limit(200)
    )
    rows = result.all()
    data = [ToolOut.model_validate(row) for row in rows]

    # Custom tools (personal + org) — select only needed columns
    if org_id:
        if await org_scope.org_role(db, current_user.id, org_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "ORG_NOT_FOUND", "message": "Organization not found"})
    else:
        org_data = await get_active_org(current_user, db)
        org_id = org_data[1].id if org_data else None
    ct_filter = and_(CustomTool.is_active.is_(True), org_scope.visible(CustomTool, current_user.id, org_id))

    custom_result = await db.execute(
        select(
            CustomTool.name,
            CustomTool.display_name,
            CustomTool.description,
            CustomTool.input_schema,
            CustomTool.org_id,
        )
        .where(ct_filter)
        .order_by(CustomTool.name)
        .limit(100)
    )

    for row in custom_result.all():
        data.append(ToolOut(
            name=row.name,
            display_name=row.display_name,
            description=row.description,
            input_schema=row.input_schema,
            category="custom",
            is_custom=True,
            scope="org" if row.org_id else "personal",
        ))

    # MCP tools (from user's active MCP servers)
    mcp_result = await db.execute(
        select(McpServer.name, McpServerTool.name, McpServerTool.description, McpServerTool.input_schema,
               McpServer.org_id, McpServerTool.call_name, McpServerTool.annotations, McpServerTool.ask_before,
               McpServer.id, McpServer.last_error)
        .join(McpServerTool, McpServerTool.server_id == McpServer.id)
        .where(McpServer.is_active.is_(True), org_scope.visible(McpServer, current_user.id, org_id),
               McpServerTool.is_enabled.is_(True), McpServerTool.state == "approved")
        .order_by(McpServer.name, McpServerTool.name)
        .limit(1000)
    )

    for row in mcp_result.all():
        (server_name, tool_name, tool_desc, tool_schema, server_org, tool_call_name, annotations, ask_before,
         server_id, server_error) = row
        data.append(ToolOut(
            name=tool_call_name,
            display_name=f"{tool_name} · {server_name} (MCP)",
            mcp_tool_name=tool_name,
            mcp_server_id=server_id,
            # Its last check failed: runs may not reach these tools.
            mcp_server_error=bool(server_error),
            description=tool_desc or f"MCP tool from {server_name}",
            input_schema=tool_schema or {},
            category="mcp",
            is_custom=False,
            is_mcp=True,
            mcp_server_name=server_name,
            # Every MCP tool acts outside; its risk is the server's word (display only).
            acts_outside=True,
            mcp_risk=mcp_trust.risk(annotations),
            asks_before=ask_before,
            scope="org" if server_org else "personal",
        ))

    return {
        "status": "success",
        "data": [t.model_dump() for t in data],
    }
