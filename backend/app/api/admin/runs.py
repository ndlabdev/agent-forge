"""Admin run monitoring endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.run import Run
from app.models.user import User
from app.utils.pagination import decode_cursor, encode_cursor

router = APIRouter()


@router.get("")
async def list_runs(
    status_filter: str | None = Query(None, alias="status"),
    model: str | None = None,
    user_id: str | None = None,
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all runs across the platform."""
    query = select(Run, User.email.label("owner_email")).join(
        User, Run.user_id == User.id
    )

    if status_filter:
        query = query.where(Run.status == status_filter)
    if model:
        query = query.where(Run.model_used == model)
    if user_id:
        query = query.where(Run.user_id == user_id)

    if cursor:
        cursor_dt, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Run.created_at < cursor_dt,
                (Run.created_at == cursor_dt) & (Run.id < cursor_id),
            )
        )

    count_query = select(func.count()).select_from(Run)
    if status_filter:
        count_query = count_query.where(Run.status == status_filter)
    if model:
        count_query = count_query.where(Run.model_used == model)
    if user_id:
        count_query = count_query.where(Run.user_id == user_id)
    total = await db.scalar(count_query) or 0

    query = query.order_by(Run.created_at.desc(), Run.id.desc()).limit(limit + 1)
    result = await db.execute(query)
    rows = result.all()

    has_more = len(rows) > limit
    rows = rows[:limit]

    next_cursor = None
    if has_more and rows:
        last = rows[-1].Run
        next_cursor = encode_cursor(last.created_at, last.id)

    return {
        "status": "success",
        "data": [
            {
                "id": row.Run.id,
                "agent_id": row.Run.agent_id,
                "status": row.Run.status,
                "task": row.Run.task[:200] if row.Run.task else None,
                "model_used": row.Run.model_used,
                "total_tokens": row.Run.total_tokens,
                "total_cost": row.Run.total_cost,
                "credits_used": row.Run.credits_used,
                "duration_ms": row.Run.duration_ms,
                "owner_email": row.owner_email,
                "created_at": row.Run.created_at,
            }
            for row in rows
        ],
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@router.get("/{run_id}")
async def get_run(
    run_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get full run details including steps."""
    result = await db.execute(
        select(Run, User.email.label("owner_email"))
        .join(User, Run.user_id == User.id)
        .where(Run.id == run_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_FOUND", "message": "Run not found"},
        )

    run = row.Run
    return {
        "status": "success",
        "data": {
            "id": run.id,
            "agent_id": run.agent_id,
            "user_id": run.user_id,
            "status": run.status,
            "task": run.task,
            "result": run.result,
            "error_message": run.error_message,
            "steps": run.steps,
            "model_used": run.model_used,
            "total_tokens": run.total_tokens,
            "total_cost": run.total_cost,
            "credits_used": run.credits_used,
            "duration_ms": run.duration_ms,
            "owner_email": row.owner_email,
            "started_at": run.started_at,
            "completed_at": run.completed_at,
            "created_at": run.created_at,
        },
    }
