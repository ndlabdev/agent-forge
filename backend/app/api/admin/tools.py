"""Admin tool management endpoints."""

import math

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.tool import Tool
from app.models.user import User
from app.schemas.admin import (
    AdminToolOut,
    AdminToolUpdate,
    SortOrder,
    ToolSortField,
)
from app.services import admin_service
from app.tools.registry import invalidate_tool_cache

router = APIRouter()


async def _get_tool_or_404(tool_id: str, db: AsyncSession) -> "Tool":
    """Fetch a tool by ID or raise 404."""
    result = await db.execute(select(Tool).where(Tool.id == tool_id))
    tool = result.scalar_one_or_none()
    if not tool:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TOOL_NOT_FOUND", "message": "Tool not found"},
        )
    return tool


SORT_FIELD_MAP = {
    ToolSortField.NAME: Tool.name,
    ToolSortField.CATEGORY: Tool.category,
    ToolSortField.IS_ACTIVE: Tool.is_active,
    ToolSortField.SORT_ORDER: Tool.sort_order,
    ToolSortField.CREATED_AT: Tool.created_at,
}


@router.get("")
async def list_tools(
    search: str | None = Query(None, max_length=200, description="Search by name or description"),
    category: str | None = Query(None, max_length=50, description="Filter by category"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    sort_by: ToolSortField = Query(ToolSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.ASC, description="Sort direction"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all tools with filtering, sorting, and pagination."""
    query = select(Tool)
    filters = []

    if search:
        from app.utils.query_helpers import escape_like
        pattern = f"%{escape_like(search)}%"
        filters.append(Tool.name.ilike(pattern) | Tool.display_name.ilike(pattern))

    if category:
        filters.append(Tool.category == category)

    if is_active is not None:
        filters.append(Tool.is_active == is_active)

    if filters:
        query = query.where(*filters)

    # Count
    count_query = select(func.count()).select_from(Tool)
    if filters:
        count_query = select(func.count()).select_from(
            select(Tool.id).where(*filters).subquery()
        )
    total = await db.scalar(count_query) or 0

    # Sort
    sort_column = SORT_FIELD_MAP[sort_by]
    order_clause = sort_column.asc() if sort_order == SortOrder.ASC else sort_column.desc()
    query = query.order_by(order_clause, Tool.id)

    # Paginate
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    tools = result.scalars().all()

    return {
        "status": "success",
        "data": [AdminToolOut.model_validate(t) for t in tools],
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": math.ceil(total / limit) if total > 0 else 1,
        },
    }


@router.get("/{tool_id}")
async def get_tool(
    tool_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get tool details."""
    tool = await _get_tool_or_404(tool_id, db)
    return {"status": "success", "data": AdminToolOut.model_validate(tool)}


@router.patch("/{tool_id}")
async def update_tool(
    tool_id: str,
    data: AdminToolUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update tool metadata (description, schema, category, active status, etc.)."""
    tool = await _get_tool_or_404(tool_id, db)

    updates = data.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    changes = {}
    for key, value in updates.items():
        old_value = getattr(tool, key)
        if old_value != value:
            changes[key] = {"from": old_value, "to": value}
            setattr(tool, key, value)

    if not changes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No effective changes"},
        )

    await db.flush()

    # Invalidate in-memory cache so next tool load picks up changes
    await invalidate_tool_cache()

    await admin_service.record_admin_action(
        db, admin.id, "update_tool", "tool", tool_id,
        request=request, changes=changes,
    )

    return {"status": "success", "message": "Tool updated"}


@router.post("/{tool_id}/toggle")
async def toggle_tool(
    tool_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Toggle tool active/inactive status."""
    tool = await _get_tool_or_404(tool_id, db)

    old_status = tool.is_active
    tool.is_active = not old_status
    await db.flush()

    await invalidate_tool_cache()

    await admin_service.record_admin_action(
        db, admin.id, "toggle_tool", "tool", tool_id,
        request=request,
        changes={"is_active": {"from": old_status, "to": tool.is_active}},
    )

    return {
        "status": "success",
        "message": f"Tool {'activated' if tool.is_active else 'deactivated'}",
        "data": {"is_active": tool.is_active},
    }
