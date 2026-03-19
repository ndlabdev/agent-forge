"""Public tool listing endpoint for agent creation UI."""

from fastapi import APIRouter, Depends
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_org, get_current_user
from app.core.database import get_db
from app.models.custom_tool import CustomTool
from app.models.mcp_server import McpServer, McpServerTool
from app.models.tool import Tool
from app.models.user import User
from app.schemas.tool import ToolOut
from app.utils.query_helpers import custom_tool_visibility_filter

router = APIRouter()


@router.get("")
async def list_active_tools(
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
    org_data = await get_active_org(current_user, db)
    org_id = org_data[1].id if org_data else None
    ct_filter = custom_tool_visibility_filter(CustomTool, user_id=current_user.id, org_id=org_id)

    custom_result = await db.execute(
        select(
            CustomTool.name,
            CustomTool.display_name,
            CustomTool.description,
            CustomTool.input_schema,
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
        ))

    # MCP tools (from user's active MCP servers)
    mcp_conditions = [and_(McpServer.user_id == current_user.id, McpServer.is_active.is_(True))]
    if org_id:
        mcp_conditions.append(and_(McpServer.org_id == org_id, McpServer.is_active.is_(True)))

    mcp_result = await db.execute(
        select(McpServer.name, McpServerTool.name, McpServerTool.description, McpServerTool.input_schema)
        .join(McpServerTool, McpServerTool.server_id == McpServer.id)
        .where(or_(*mcp_conditions), McpServerTool.is_enabled.is_(True))
        .order_by(McpServer.name, McpServerTool.name)
        .limit(200)
    )

    for row in mcp_result.all():
        server_name, tool_name, tool_desc, tool_schema = row
        data.append(ToolOut(
            name=f"mcp_{server_name}_{tool_name}",
            display_name=f"{tool_name} ({server_name})",
            description=tool_desc or f"MCP tool from {server_name}",
            input_schema=tool_schema or {},
            category="mcp",
            is_custom=False,
            is_mcp=True,
            mcp_server_name=server_name,
        ))

    return {
        "status": "success",
        "data": [t.model_dump() for t in data],
    }
