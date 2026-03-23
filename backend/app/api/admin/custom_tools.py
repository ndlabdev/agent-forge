"""Admin custom tool moderation endpoints."""

import math
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.custom_tool import CustomTool
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.schemas.admin import (
    AdminCustomToolDetail,
    AdminCustomToolOut,
    AdminCustomToolUpdate,
    CustomToolSortField,
    SortOrder,
)
from app.services import admin_service

router = APIRouter()

# Mapping of sort field enum to SQLAlchemy columns
SORT_FIELD_MAP = {
    CustomToolSortField.NAME: CustomTool.name,
    CustomToolSortField.CREATED_AT: CustomTool.created_at,
}


@router.get("")
async def list_custom_tools(
    # ── Search ────────────────────────────────────────────
    search: str | None = Query(None, max_length=200, description="Search by name or description"),
    # ── Filters ───────────────────────────────────────────
    is_active: bool | None = Query(None, description="Filter by active status"),
    auth_type: str | None = Query(None, max_length=50, description="Filter by auth type"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    created_from: datetime | None = Query(None, description="Created after this date"),
    created_to: datetime | None = Query(None, description="Created before this date"),
    # ── Sorting ───────────────────────────────────────────
    sort_by: CustomToolSortField = Query(CustomToolSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    # ── Pagination ────────────────────────────────────────
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    # ── Auth ──────────────────────────────────────────────
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all custom tools with advanced filtering, sorting, and pagination."""

    query = select(CustomTool, User.email.label("owner_email")).join(
        User, CustomTool.user_id == User.id
    )

    # ── Apply filters ─────────────────────────────────────
    filters = []

    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(
            or_(CustomTool.name.ilike(pattern), CustomTool.description.ilike(pattern))
        )

    if is_active is not None:
        filters.append(CustomTool.is_active == is_active)

    if auth_type is not None:
        filters.append(CustomTool.auth_type == auth_type)

    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    if created_from is not None:
        filters.append(CustomTool.created_at >= created_from)

    if created_to is not None:
        filters.append(CustomTool.created_at <= created_to)

    if filters:
        query = query.where(*filters)

    # ── Total count (with filters applied) ────────────────
    count_query = select(func.count()).select_from(
        select(CustomTool.id).join(User, CustomTool.user_id == User.id).subquery()
    )
    if filters:
        count_query = select(func.count()).select_from(
            select(CustomTool.id).join(User, CustomTool.user_id == User.id).where(*filters).subquery()
        )
    total = await db.scalar(count_query) or 0

    # ── Sorting ───────────────────────────────────────────
    sort_column = SORT_FIELD_MAP[sort_by]

    if sort_order == SortOrder.ASC:
        order_clause = sort_column.asc().nullslast()
    else:
        order_clause = sort_column.desc().nullslast()

    query = query.order_by(order_clause, CustomTool.id.desc())

    # __ Offset pagination ─────────────────────────────────
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    tools_out = [
        AdminCustomToolOut(
            id=row.CustomTool.id,
            name=row.CustomTool.name,
            display_name=row.CustomTool.display_name,
            description=row.CustomTool.description,
            http_method=row.CustomTool.http_method,
            auth_type=row.CustomTool.auth_type,
            is_active=row.CustomTool.is_active,
            owner_email=row.owner_email,
            user_id=row.CustomTool.user_id,
            created_at=row.CustomTool.created_at,
        )
        for row in rows
    ]

    total_pages = math.ceil(total / limit) if total > 0 else 1

    return {
        "status": "success",
        "data": tools_out,
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
    }


@router.get("/{tool_id}")
async def get_custom_tool(
    tool_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get full custom tool details."""
    result = await db.execute(
        select(CustomTool, User.email.label("owner_email"))
        .join(User, CustomTool.user_id == User.id)
        .where(CustomTool.id == tool_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CUSTOM_TOOL_NOT_FOUND", "message": "Custom tool not found"},
        )

    tool = row.CustomTool
    return {
        "status": "success",
        "data": AdminCustomToolDetail(
            id=tool.id,
            name=tool.name,
            display_name=tool.display_name,
            description=tool.description,
            input_schema=tool.input_schema or {},
            http_method=tool.http_method,
            url_template=tool.url_template,
            headers_template=tool.headers_template or {},
            body_template=tool.body_template,
            query_params_template=tool.query_params_template,
            auth_type=tool.auth_type,
            timeout_seconds=tool.timeout_seconds,
            is_active=tool.is_active,
            owner_email=row.owner_email,
            user_id=tool.user_id,
            created_at=tool.created_at,
            updated_at=tool.updated_at,
        ),
    }


@router.patch("/{tool_id}")
async def update_custom_tool(
    tool_id: str,
    data: AdminCustomToolUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Moderate a custom tool (deactivate)."""
    result = await db.execute(select(CustomTool).where(CustomTool.id == tool_id))
    tool = result.scalar_one_or_none()
    if not tool:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CUSTOM_TOOL_NOT_FOUND", "message": "Custom tool not found"},
        )

    updates = data.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    # Record changes for audit
    changes = {}
    for key, value in updates.items():
        old_value = getattr(tool, key)
        if old_value != value:
            changes[key] = {"from": old_value, "to": value}
            setattr(tool, key, value)

    if not changes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    await db.flush()

    await admin_service.record_admin_action(
        db, admin.id, "moderate_custom_tool", "custom_tool", tool_id,
        request=request, changes=changes,
    )

    return {"status": "success", "message": "Custom tool updated"}
