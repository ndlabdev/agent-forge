import base64
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select, and_, or_

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import run_rate_limit
from app.models.agent import Agent
from app.models.run import Run
from app.models.user import User
from app.schemas.run import RunCreate, RunOut
from app.workers.tasks import run_agent_task

agents_router = APIRouter()
runs_router = APIRouter()

MAX_CONCURRENT_RUNS = 3


def _run_response(run: Run) -> dict:
    return {
        "status": "success",
        "data": RunOut.model_validate(run).model_dump(),
    }


def _encode_cursor(created_at: datetime, record_id: str) -> str:
    raw = f"{created_at.isoformat()}|{record_id}"
    return base64.b64encode(raw.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        raw = base64.b64decode(cursor.encode()).decode()
        ts_str, record_id = raw.split("|", 1)
        return datetime.fromisoformat(ts_str), record_id
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_CURSOR", "message": "Invalid pagination cursor"},
        )


@agents_router.post("/{agent_id}/run", status_code=status.HTTP_201_CREATED)
async def create_run(
    agent_id: str,
    body: RunCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rate_limit),
) -> dict:
    result = await db.execute(
        select(Agent).where(
            and_(Agent.id == agent_id, Agent.user_id == current_user.id, Agent.is_active == True)  # noqa: E712
        )
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found"},
        )

    if current_user.credits < 1:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={"code": "INSUFFICIENT_CREDITS", "message": "Not enough credits to run agent"},
        )

    active_count_result = await db.execute(
        select(func.count()).select_from(Run).where(
            and_(Run.user_id == current_user.id, Run.status.in_(["pending", "running"]))
        )
    )
    if active_count_result.scalar() >= MAX_CONCURRENT_RUNS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "CONCURRENT_LIMIT_EXCEEDED",
                "message": f"Maximum {MAX_CONCURRENT_RUNS} concurrent runs allowed",
            },
        )

    run = Run(
        agent_id=agent_id,
        user_id=current_user.id,
        task=body.task,
        status="pending",
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    run_agent_task.delay(run.id)

    return _run_response(run)


@runs_router.get("")
async def list_runs(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    agent_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    query = (
        select(Run)
        .where(Run.user_id == current_user.id)
        .order_by(Run.created_at.desc(), Run.id.desc())
        .limit(limit + 1)
    )

    if agent_id:
        query = query.where(Run.agent_id == agent_id)

    if cursor:
        cursor_ts, cursor_id = _decode_cursor(cursor)
        query = query.where(
            or_(
                Run.created_at < cursor_ts,
                and_(Run.created_at == cursor_ts, Run.id < cursor_id),
            )
        )

    result = await db.execute(query)
    runs = result.scalars().all()

    has_more = len(runs) > limit
    items = runs[:limit]
    next_cursor = _encode_cursor(items[-1].created_at, items[-1].id) if has_more else None

    return {
        "status": "success",
        "data": [RunOut.model_validate(r).model_dump() for r in items],
        "meta": {"next_cursor": next_cursor},
    }


@runs_router.get("/{run_id}")
async def get_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(Run).where(
            and_(Run.id == run_id, Run.user_id == current_user.id)
        )
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_FOUND", "message": "Run not found"},
        )
    return _run_response(run)
