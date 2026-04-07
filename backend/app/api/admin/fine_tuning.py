"""Admin fine-tune job management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.fine_tune import FineTuneDataset, FineTuneJob
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.utils.admin_pagination import paginated_list, paginated_response
from app.schemas.admin import (
    AdminFineTuneJobOut,
    AdminFineTuneJobDetail,
    FineTuneJobSortField,
    SortOrder,
)

router = APIRouter()

SORT_FIELD_MAP = {
    FineTuneJobSortField.STATUS: FineTuneJob.status,
    FineTuneJobSortField.CREATED_AT: FineTuneJob.created_at,
}


@router.get("")
async def list_fine_tune_jobs(
    search: str | None = Query(None, max_length=200, description="Search by agent name"),
    status_filter: str | None = Query(None, alias="status", max_length=50, description="Filter by status"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    sort_by: FineTuneJobSortField = Query(FineTuneJobSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all fine-tune jobs with filtering, sorting, and pagination."""
    data_query = (
        select(FineTuneJob, Agent.name.label("agent_name"), User.email.label("owner_email"))
        .join(Agent, FineTuneJob.agent_id == Agent.id)
        .join(User, FineTuneJob.user_id == User.id)
    )
    count_base = (
        select(FineTuneJob.id)
        .join(Agent, FineTuneJob.agent_id == Agent.id)
        .join(User, FineTuneJob.user_id == User.id)
    )

    filters: list = []
    if search:
        filters.append(Agent.name.ilike(f"%{escape_like(search)}%"))
    if status_filter:
        filters.append(FineTuneJob.status == status_filter)
    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    rows, total = await paginated_list(
        db,
        data_query=data_query,
        count_base=count_base,
        filters=filters,
        sort_column=SORT_FIELD_MAP[sort_by],
        sort_order=sort_order,
        tiebreaker=FineTuneJob.id,
        page=page,
        limit=limit,
    )

    items = [
        AdminFineTuneJobOut(
            id=row.FineTuneJob.id,
            agent_id=row.FineTuneJob.agent_id,
            agent_name=row.agent_name,
            base_model=row.FineTuneJob.base_model,
            status=row.FineTuneJob.status,
            trained_tokens=row.FineTuneJob.trained_tokens,
            run_count=row.FineTuneJob.run_count,
            error_message=row.FineTuneJob.error_message,
            owner_email=row.owner_email,
            user_id=row.FineTuneJob.user_id,
            created_at=row.FineTuneJob.created_at,
        )
        for row in rows
    ]

    return paginated_response(items, page=page, limit=limit, total=total)


@router.get("/{job_id}")
async def get_fine_tune_job(
    job_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(
            FineTuneJob,
            Agent.name.label("agent_name"),
            User.email.label("owner_email"),
            FineTuneDataset.name.label("dataset_name"),
        )
        .join(Agent, FineTuneJob.agent_id == Agent.id)
        .join(User, FineTuneJob.user_id == User.id)
        .outerjoin(FineTuneDataset, FineTuneJob.dataset_id == FineTuneDataset.id)
        .where(FineTuneJob.id == job_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND", "message": "Fine-tune job not found"},
        )

    job = row.FineTuneJob
    return {
        "status": "success",
        "data": AdminFineTuneJobDetail(
            id=job.id, agent_id=job.agent_id, agent_name=row.agent_name,
            base_model=job.base_model, status=job.status,
            trained_tokens=job.trained_tokens, run_count=job.run_count,
            error_message=job.error_message, owner_email=row.owner_email,
            user_id=job.user_id, created_at=job.created_at,
            dataset_id=job.dataset_id, dataset_name=row.dataset_name,
            openai_job_id=job.openai_job_id, openai_model_id=job.openai_model_id,
            epochs=job.epochs, training_file_id=job.training_file_id,
            started_at=job.started_at, completed_at=job.completed_at,
            updated_at=job.updated_at,
        ),
    }
