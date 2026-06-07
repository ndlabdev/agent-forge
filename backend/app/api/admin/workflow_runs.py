"""Admin workflow-run monitoring endpoints (read-only)."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.run import Run
from app.models.user import User
from app.models.workflow import Workflow
from app.models.workflow_run import WorkflowRun
from app.utils.query_helpers import escape_like
from app.utils.admin_pagination import paginated_list, paginated_response
from app.schemas.admin import (
    AdminWorkflowRunChild,
    AdminWorkflowRunDetail,
    AdminWorkflowRunOut,
    SortOrder,
    WorkflowRunSortField,
)

router = APIRouter()

SORT_FIELD_MAP = {
    WorkflowRunSortField.STATUS: WorkflowRun.status,
    WorkflowRunSortField.TOTAL_COST: WorkflowRun.total_cost,
    WorkflowRunSortField.CREDITS: WorkflowRun.total_credits_used,
    WorkflowRunSortField.DURATION: WorkflowRun.duration_ms,
    WorkflowRunSortField.CREATED_AT: WorkflowRun.created_at,
}


@router.get("")
async def list_workflow_runs(
    status_filter: str | None = Query(None, alias="status", max_length=20, description="Filter by status"),
    workflow_id: str | None = Query(None, max_length=64, description="Filter by workflow"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    created_from: datetime | None = Query(None, description="Created after this date"),
    created_to: datetime | None = Query(None, description="Created before this date"),
    sort_by: WorkflowRunSortField = Query(WorkflowRunSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all workflow runs across the platform with filters + pagination."""
    data_query = (
        select(
            WorkflowRun,
            Workflow.name.label("workflow_name"),
            User.email.label("owner_email"),
        )
        .join(Workflow, WorkflowRun.workflow_id == Workflow.id)
        .join(User, WorkflowRun.user_id == User.id)
    )
    count_base = (
        select(WorkflowRun.id)
        .join(Workflow, WorkflowRun.workflow_id == Workflow.id)
        .join(User, WorkflowRun.user_id == User.id)
    )

    filters: list = []
    if status_filter:
        filters.append(WorkflowRun.status == status_filter)
    if workflow_id:
        filters.append(WorkflowRun.workflow_id == workflow_id)
    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))
    if created_from is not None:
        filters.append(WorkflowRun.created_at >= created_from)
    if created_to is not None:
        filters.append(WorkflowRun.created_at <= created_to)

    rows, total = await paginated_list(
        db,
        data_query=data_query,
        count_base=count_base,
        filters=filters,
        sort_column=SORT_FIELD_MAP[sort_by],
        sort_order=sort_order,
        tiebreaker=WorkflowRun.id,
        page=page,
        limit=limit,
    )

    items = [
        AdminWorkflowRunOut(
            id=row.WorkflowRun.id,
            workflow_id=row.WorkflowRun.workflow_id,
            workflow_name=row.workflow_name,
            status=row.WorkflowRun.status,
            current_step=row.WorkflowRun.current_step,
            total_steps=row.WorkflowRun.total_steps,
            total_credits_used=row.WorkflowRun.total_credits_used,
            total_cost=float(row.WorkflowRun.total_cost or 0),
            duration_ms=row.WorkflowRun.duration_ms,
            owner_email=row.owner_email,
            created_at=row.WorkflowRun.created_at,
        )
        for row in rows
    ]

    return paginated_response(items, page=page, limit=limit, total=total)


@router.get("/{workflow_run_id}")
async def get_workflow_run(
    workflow_run_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get a workflow run with its child runs (one per executed step/branch)."""
    result = await db.execute(
        select(
            WorkflowRun,
            Workflow.name.label("workflow_name"),
            User.email.label("owner_email"),
        )
        .join(Workflow, WorkflowRun.workflow_id == Workflow.id)
        .join(User, WorkflowRun.user_id == User.id)
        .where(WorkflowRun.id == workflow_run_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WORKFLOW_RUN_NOT_FOUND", "message": "Workflow run not found"},
        )

    wfr = row.WorkflowRun
    child_rows = (
        await db.execute(
            select(
                Run.id, Run.agent_id, Run.status, Run.credits_used, Run.total_cost,
                Agent.name.label("agent_name"),
            )
            .outerjoin(Agent, Run.agent_id == Agent.id)
            .where(Run.workflow_run_id == workflow_run_id)
            .order_by(Run.created_at.asc())
        )
    ).all()

    children = [
        AdminWorkflowRunChild(
            id=r.id,
            agent_id=r.agent_id,
            agent_name=r.agent_name,
            status=r.status,
            credits_used=r.credits_used or 0,
            total_cost=float(r.total_cost or 0),
        )
        for r in child_rows
    ]

    return {
        "status": "success",
        "data": AdminWorkflowRunDetail(
            id=wfr.id,
            workflow_id=wfr.workflow_id,
            workflow_name=row.workflow_name,
            status=wfr.status,
            current_step=wfr.current_step,
            total_steps=wfr.total_steps,
            total_credits_used=wfr.total_credits_used,
            total_cost=float(wfr.total_cost or 0),
            duration_ms=wfr.duration_ms,
            owner_email=row.owner_email,
            created_at=wfr.created_at,
            input=wfr.input,
            result=wfr.result,
            error_message=wfr.error_message,
            started_at=wfr.started_at,
            completed_at=wfr.completed_at,
            child_runs=children,
        ),
    }
