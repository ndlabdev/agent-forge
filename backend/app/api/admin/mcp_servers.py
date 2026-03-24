"""Admin MCP server management endpoints."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.mcp_server import McpServer, McpServerTool
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.utils.admin_pagination import paginated_list, paginated_response
from app.schemas.admin import (
    AdminMcpServerOut,
    AdminMcpServerDetail,
    McpServerSortField,
    SortOrder,
)

router = APIRouter()

SORT_FIELD_MAP = {
    McpServerSortField.NAME: McpServer.name,
    McpServerSortField.CREATED_AT: McpServer.created_at,
}


@router.get("")
async def list_mcp_servers(
    search: str | None = Query(None, max_length=200, description="Search by name or url"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    created_from: datetime | None = Query(None, description="Created after this date"),
    created_to: datetime | None = Query(None, description="Created before this date"),
    sort_by: McpServerSortField = Query(McpServerSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all MCP servers with advanced filtering, sorting, and pagination."""
    # Subquery for tool count
    tool_count_sq = (
        select(
            McpServerTool.server_id,
            func.count(McpServerTool.id).label("tool_count"),
        )
        .group_by(McpServerTool.server_id)
        .subquery()
    )

    data_query = (
        select(
            McpServer,
            User.email.label("owner_email"),
            func.coalesce(tool_count_sq.c.tool_count, 0).label("tool_count"),
        )
        .join(User, McpServer.user_id == User.id)
        .outerjoin(tool_count_sq, McpServer.id == tool_count_sq.c.server_id)
    )
    count_base = (
        select(McpServer.id)
        .join(User, McpServer.user_id == User.id)
    )

    filters: list = []
    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(
            or_(McpServer.name.ilike(pattern), McpServer.url.ilike(pattern))
        )
    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))
    if created_from is not None:
        filters.append(McpServer.created_at >= created_from)
    if created_to is not None:
        filters.append(McpServer.created_at <= created_to)

    # Handle TOOL_COUNT sort specially (derived column)
    if sort_by == McpServerSortField.TOOL_COUNT:
        sort_col = func.coalesce(tool_count_sq.c.tool_count, 0)
    else:
        sort_col = SORT_FIELD_MAP[sort_by]

    rows, total = await paginated_list(
        db,
        data_query=data_query,
        count_base=count_base,
        filters=filters,
        sort_column=sort_col,
        sort_order=sort_order,
        tiebreaker=McpServer.id,
        page=page,
        limit=limit,
    )

    items = [
        AdminMcpServerOut(
            id=row.McpServer.id,
            name=row.McpServer.name,
            url=row.McpServer.url,
            transport=row.McpServer.transport,
            is_active=row.McpServer.is_active,
            tool_count=row.tool_count,
            owner_email=row.owner_email,
            user_id=row.McpServer.user_id,
            created_at=row.McpServer.created_at,
        )
        for row in rows
    ]

    return paginated_response(items, page=page, limit=limit, total=total)


@router.get("/{server_id}")
async def get_mcp_server(
    server_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get full MCP server details."""
    tool_count_sq = (
        select(func.count(McpServerTool.id).label("tool_count"))
        .where(McpServerTool.server_id == server_id)
        .correlate(McpServer)
        .scalar_subquery()
    )

    result = await db.execute(
        select(
            McpServer,
            User.email.label("owner_email"),
            tool_count_sq.label("tool_count"),
        )
        .join(User, McpServer.user_id == User.id)
        .where(McpServer.id == server_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MCP_SERVER_NOT_FOUND", "message": "MCP server not found"},
        )

    server = row.McpServer
    return {
        "status": "success",
        "data": AdminMcpServerDetail(
            id=server.id,
            name=server.name,
            url=server.url,
            transport=server.transport,
            auth_type=server.auth_type,
            is_active=server.is_active,
            tool_count=row.tool_count or 0,
            last_discovered_at=server.last_discovered_at,
            last_error=server.last_error,
            owner_email=row.owner_email,
            user_id=server.user_id,
            created_at=server.created_at,
            updated_at=server.updated_at,
        ),
    }
