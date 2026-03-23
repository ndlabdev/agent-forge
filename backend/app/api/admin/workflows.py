"""Admin workflow moderation endpoints."""

import math
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.workflow import Workflow
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.schemas.admin import (
    AdminWorkflowDetail,
    AdminWorkflowOut,
    AdminWorkflowUpdate,
    WorkflowSortField,
    SortOrder,
)
from app.services import admin_service

router = APIRouter()

# Mapping of sort field enum to SQLAlchemy columns
SORT_FIELD_MAP = {
    WorkflowSortField.NAME: Workflow.name,
    WorkflowSortField.STEP_COUNT: func.json_array_length(Workflow.steps),
    WorkflowSortField.CREATED_AT: Workflow.created_at,
}


@router.get("")
async def list_workflows(
    # ── Search ────────────────────────────────────────────
    search: str | None = Query(None, max_length=200, description="Search by name or description"),
    # ── Filters ───────────────────────────────────────────
    is_active: bool | None = Query(None, description="Filter by active status"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    created_from: datetime | None = Query(None, description="Created after this date"),
    created_to: datetime | None = Query(None, description="Created before this date"),
    # ── Sorting ───────────────────────────────────────────
    sort_by: WorkflowSortField = Query(WorkflowSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    # ── Pagination ────────────────────────────────────────
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    # ── Auth ──────────────────────────────────────────────
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all workflows with advanced filtering, sorting, and pagination."""

    step_count_expr = func.json_array_length(Workflow.steps)

    query = select(
        Workflow,
        User.email.label("owner_email"),
        step_count_expr.label("step_count"),
    ).join(User, Workflow.user_id == User.id)

    # ── Apply filters ─────────────────────────────────────
    filters = []

    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(
            or_(Workflow.name.ilike(pattern), Workflow.description.ilike(pattern))
        )

    if is_active is not None:
        filters.append(Workflow.is_active == is_active)

    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    if created_from is not None:
        filters.append(Workflow.created_at >= created_from)

    if created_to is not None:
        filters.append(Workflow.created_at <= created_to)

    if filters:
        query = query.where(*filters)

    # ── Total count (with filters applied) ────────────────
    count_query = select(func.count()).select_from(
        select(Workflow.id).join(User, Workflow.user_id == User.id).subquery()
    )
    if filters:
        count_query = select(func.count()).select_from(
            select(Workflow.id).join(User, Workflow.user_id == User.id).where(*filters).subquery()
        )
    total = await db.scalar(count_query) or 0

    # ── Sorting ───────────────────────────────────────────
    sort_column = SORT_FIELD_MAP[sort_by]

    if sort_order == SortOrder.ASC:
        order_clause = sort_column.asc().nullslast()
    else:
        order_clause = sort_column.desc().nullslast()

    query = query.order_by(order_clause, Workflow.id.desc())

    # ── Offset pagination ─────────────────────────────────
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    workflows_out = [
        AdminWorkflowOut(
            id=row.Workflow.id,
            name=row.Workflow.name,
            description=row.Workflow.description,
            is_active=row.Workflow.is_active,
            total_runs=row.Workflow.total_runs,
            step_count=row.step_count or 0,
            owner_email=row.owner_email,
            user_id=row.Workflow.user_id,
            created_at=row.Workflow.created_at,
        )
        for row in rows
    ]

    total_pages = math.ceil(total / limit) if total > 0 else 1

    return {
        "status": "success",
        "data": workflows_out,
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
    }


@router.get("/{workflow_id}")
async def get_workflow(
    workflow_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get full workflow details."""
    step_count_expr = func.json_array_length(Workflow.steps)

    result = await db.execute(
        select(
            Workflow,
            User.email.label("owner_email"),
            step_count_expr.label("step_count"),
        )
        .join(User, Workflow.user_id == User.id)
        .where(Workflow.id == workflow_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WORKFLOW_NOT_FOUND", "message": "Workflow not found"},
        )

    workflow = row.Workflow
    return {
        "status": "success",
        "data": AdminWorkflowDetail(
            id=workflow.id,
            name=workflow.name,
            description=workflow.description,
            steps=workflow.steps or [],
            is_active=workflow.is_active,
            total_runs=workflow.total_runs,
            step_count=row.step_count or 0,
            owner_email=row.owner_email,
            user_id=workflow.user_id,
            created_at=workflow.created_at,
            updated_at=workflow.updated_at,
        ),
    }


@router.patch("/{workflow_id}")
async def update_workflow(
    workflow_id: str,
    data: AdminWorkflowUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Moderate a workflow (deactivate)."""
    result = await db.execute(select(Workflow).where(Workflow.id == workflow_id))
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WORKFLOW_NOT_FOUND", "message": "Workflow not found"},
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
        old_value = getattr(workflow, key)
        if old_value != value:
            changes[key] = {"from": old_value, "to": value}
            setattr(workflow, key, value)

    if not changes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    await db.flush()

    await admin_service.record_admin_action(
        db, admin.id, "moderate_workflow", "workflow", workflow_id,
        request=request, changes=changes,
    )

    return {"status": "success", "message": "Workflow updated"}
