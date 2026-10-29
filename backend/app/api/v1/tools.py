"""Public tool listing endpoint for agent creation UI."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_org, get_current_user
from app.core.database import get_db
from app.models.custom_tool import CustomTool
from app.models.mcp_server import McpServer, McpServerTool
from app.tools import custom_templates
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
            CustomTool.http_method,
            CustomTool.ask_before,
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
            # It calls another service (docs/CUSTOM_TOOLS_PLAN.md CT1); its method says what it does.
            acts_outside=True,
            risk=custom_templates.risk(row.http_method),
            asks_before=row.ask_before,
        ))

    # MCP tools (from user's active MCP servers)
    mcp_result = await db.execute(
        select(McpServer.name, McpServerTool.name, McpServerTool.description, McpServerTool.input_schema,
               McpServer.org_id, McpServerTool.call_name, McpServerTool.annotations, McpServerTool.ask_before,
               McpServer.id, McpServer.last_error, McpServer.app_key)
        .join(McpServerTool, McpServerTool.server_id == McpServer.id)
        .where(McpServer.is_active.is_(True), org_scope.visible(McpServer, current_user.id, org_id),
               McpServerTool.is_enabled.is_(True), McpServerTool.state == "approved")
        .order_by(McpServer.name, McpServerTool.name)
        .limit(1000)
    )

    for row in mcp_result.all():
        (server_name, tool_name, tool_desc, tool_schema, server_org, tool_call_name, annotations, ask_before,
         server_id, server_error, app_key) = row
        # An app connected from the Apps page reads as the app; its risk shows
        # only when the app declares it (unsaid, the MCP default "may delete" alarms).
        declared = bool(annotations) and ("readOnlyHint" in annotations or "destructiveHint" in annotations)
        risk = mcp_trust.risk(annotations) if declared or not app_key else None
        data.append(ToolOut(
            name=tool_call_name,
            display_name=f"{tool_name} · {server_name}" + ("" if app_key else " (MCP)"),
            mcp_tool_name=tool_name,
            mcp_server_id=server_id,
            mcp_app_key=app_key,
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
            mcp_risk=risk,
            risk=risk,
            asks_before=ask_before,
            scope="org" if server_org else "personal",
        ))

    return {
        "status": "success",
        "data": [t.model_dump() for t in data],
    }


@router.get("/status", summary="Why tools an agent has don't reach its runs")
async def tool_statuses(
    names: list[str] = Query(default=[], max_length=50),
    org_id: str | None = Query(default=None, max_length=50, description=(
        "The organization of the agent (you must be in it). Default: the one selected in the app.")),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """For an agent's tool chips and a run's missing tools: each name with
    its source and what keeps it from runs. MCP tools: their server's say
    (api/v1/mcp_servers.mcp_tool_statuses). Custom tools: ``deleted`` (one
    of that name was, in a space you see), ``unknown``, or ``ok``. Only
    about what the person can see."""
    from app.api.v1.mcp_servers import mcp_tool_statuses, status_org
    from app.tools.mcp.naming import is_mcp_name
    org_id = await status_org(db, current_user, org_id)
    wanted = list(dict.fromkeys(n[:64] for n in names))
    mcp = {s["name"]: {**s, "source": "mcp"} for s in await mcp_tool_statuses(
        db, current_user.id, org_id, [n for n in wanted if is_mcp_name(n)])}
    custom = [n for n in wanted if not is_mcp_name(n)]
    found: dict[str, dict] = {}
    if custom:
        rows = (await db.execute(select(CustomTool.name, CustomTool.display_name, CustomTool.is_active).where(
            CustomTool.name.in_(custom), org_scope.visible(CustomTool, current_user.id, org_id))
            .order_by(CustomTool.is_active.desc(), CustomTool.updated_at.desc()))).all()
        for row in rows:
            if row.name in found:
                continue  # one in use outranks deleted ones
            found[row.name] = {"name": row.name, "tool": row.display_name, "server_id": None, "server_name": None,
                               "reason": "ok" if row.is_active else "deleted", "source": "custom"}
    data = []
    for n in wanted:
        if n in mcp:
            data.append(mcp[n])
        else:
            data.append(found.get(n) or {"name": n, "tool": None, "server_id": None, "server_name": None,
                                         "reason": "unknown", "source": "custom"})
    return {"status": "success", "data": data}
