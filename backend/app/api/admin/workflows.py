"""Admin workflow moderation endpoints."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.workflow import Workflow
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.utils.admin_pagination import paginated_list, paginated_response
from app.schemas.admin import (
    AdminWorkflowDetail,
    AdminWorkflowOut,
    AdminWorkflowUpdate,
    WorkflowSortField,
    SortOrder,
)
from app.services import admin_service

router = APIRouter()

SORT_FIELD_MAP = {
    WorkflowSortField.NAME: Workflow.name,
    WorkflowSortField.STEP_COUNT: func.jsonb_array_length(Workflow.steps),
    WorkflowSortField.CREATED_AT: Workflow.created_at,
}


@router.get("")
async def list_workflows(
    search: str | None = Query(None, max_length=200, description="Search by name or description"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    created_from: datetime | None = Query(None, description="Created after this date"),
    created_to: datetime | None = Query(None, description="Created before this date"),
    sort_by: WorkflowSortField = Query(WorkflowSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all workflows with advanced filtering, sorting, and pagination."""
    step_count_expr = func.jsonb_array_length(Workflow.steps)

    data_query = (
        select(
            Workflow,
            User.email.label("owner_email"),
            step_count_expr.label("step_count"),
        )
        .join(User, Workflow.user_id == User.id)
    )
    count_base = (
        select(Workflow.id)
        .join(User, Workflow.user_id == User.id)
    )

    filters: list = []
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

    rows, total = await paginated_list(
        db,
        data_query=data_query,
        count_base=count_base,
        filters=filters,
        sort_column=SORT_FIELD_MAP[sort_by],
        sort_order=sort_order,
        tiebreaker=Workflow.id,
        page=page,
        limit=limit,
    )

    items = [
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

    return paginated_response(items, page=page, limit=limit, total=total)


@router.get("/{workflow_id}")
async def get_workflow(
    workflow_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get full workflow details."""
    step_count_expr = func.jsonb_array_length(Workflow.steps)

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

    # Resolve agent names for each step
    steps = workflow.steps or []
    agent_ids = {s["agent_id"] for s in steps if s.get("agent_id")}
    agent_name_map: dict[str, str] = {}
    if agent_ids:
        agent_rows = await db.execute(
            select(Agent.id, Agent.name).where(Agent.id.in_(agent_ids))
        )
        agent_name_map = {r.id: r.name for r in agent_rows}
    enriched_steps = [
        {**s, "agent_name": agent_name_map.get(s.get("agent_id", ""))}
        for s in steps
    ]

    return {
        "status": "success",
        "data": AdminWorkflowDetail(
            id=workflow.id,
            name=workflow.name,
            description=workflow.description,
            steps=enriched_steps,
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
) -> dict:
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
