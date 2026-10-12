import asyncio
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent
from app.core import run_cost
from app.core.database import get_db
from app.core.llm_router import get_models
from app.core.rate_limit import check_rate_limit
from app.models.batch_run import BatchItemStatus, BatchRun, BatchRunItem, BatchRunStatus
from app.models.organization import Organization
from app.models.run import Run
from app.models.user import User
from app.schemas.batch_run import BatchRunCreate, BatchRunOut, BatchRunItemOut
from app.schemas.responses import BatchRunResponse, BatchRunDetailResponse, BatchRunListResponse, BatchRunEstimateResponse
from app.schemas.pipeline import has_approval_step
from app.workers import batch_runner
from app.workers.tasks import advance_batch_task

logger = logging.getLogger(__name__)

agents_router = APIRouter()
batch_router = APIRouter()


async def _get_preflight_context(agent_id: str, current_user: User, db: AsyncSession, sample_task: str = "sample") -> dict:
    """Shared preflight: get agent, org tier, model, credit cost, BYOK status."""
    agent = await get_owned_agent(agent_id, current_user.id, db)

    db_models = await get_models(db)
    org = None
    if agent.org_id:
        org_result = await db.execute(
            select(Organization).where(and_(Organization.id == agent.org_id, Organization.is_active == True))  # noqa: E712
        )
        org = org_result.scalar_one_or_none()

    effective_tier = org.tier if org else current_user.tier
    # What one task costs: the agent's model — or, for an agent with steps, its steps.
    cost = await run_cost.estimate(
        db, agent, user_id=current_user.id, tier=effective_tier, sample_task=sample_task, db_models=db_models)
    available_credits = (org.credits if org else current_user.credits) if not cost.byok else float("inf")

    return {
        "agent": agent,
        "model": cost.model,
        "credit_cost": cost.credits,
        "has_byok": cost.byok,
        "available_credits": available_credits,
        "effective_tier": effective_tier,
    }


def _require_plan(ctx: dict) -> None:
    # Batch runs are a Pro+ feature (matches the frontend gate). The effective
    # tier, so a Business/Pro org's agent qualifies and a free one does not.
    if ctx["effective_tier"] == "free":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "UPGRADE_REQUIRED", "message": "Batch runs require a Pro or Business plan."},
        )


def _require_credits(ctx: dict, tasks: int) -> None:
    total_cost = ctx["credit_cost"] * tasks
    if not ctx["has_byok"] and ctx["available_credits"] < total_cost:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "INSUFFICIENT_CREDITS",
                "message": f"Need {total_cost} credits for {tasks} tasks ({ctx['credit_cost']}/task)",
            },
        )


async def _require_room(db: AsyncSession, user_id: str) -> None:
    """A few batches per account at a time: they share the runs queue with
    everyone. (Serialised per user, so two requests can't both take the last place.)"""
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"batch:{user_id}"))))
    active_batches = (await db.execute(
        select(func.count()).select_from(BatchRun).where(
            BatchRun.user_id == user_id, BatchRun.status.in_(BatchRunStatus.ACTIVE))
    )).scalar_one()
    if active_batches >= batch_runner.MAX_ACTIVE_BATCHES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "TOO_MANY_BATCHES",
                    "message": f"You already have {active_batches} batches running. Wait for one to finish, or cancel it."},
        )


async def _owned_batch(db: AsyncSession, batch_id: str, user_id: str, *, lock: bool = False) -> BatchRun:
    query = select(BatchRun).where(and_(BatchRun.id == batch_id, BatchRun.user_id == user_id))
    batch = (await db.execute(query.with_for_update() if lock else query)).scalar_one_or_none()
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BATCH_NOT_FOUND", "message": "Batch run not found"},
        )
    return batch


async def _start(batch_id: str) -> None:
    """Hand out its first items. (If the broker is down the batch sweep does it within a minute.)"""
    try:
        await asyncio.to_thread(advance_batch_task.delay, batch_id)
    except Exception:
        logger.warning("batch_advance_enqueue_failed batch=%s", batch_id, exc_info=True)


@agents_router.post(
    "/{agent_id}/batch-runs/estimate",
    summary="Estimate credits for a batch run",
    response_model=BatchRunEstimateResponse,
)
async def estimate_batch(
    agent_id: str,
    body: BatchRunCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ctx = await _get_preflight_context(agent_id, current_user, db)
    total_tasks = len(body.tasks)
    total_credits = ctx["credit_cost"] * total_tasks

    return {
        "status": "success",
        "data": {
            "total_tasks": total_tasks,
            "credit_cost_per_task": ctx["credit_cost"],
            "total_credits": total_credits,
            "model": ctx["model"],
            "has_byok": ctx["has_byok"],
        },
    }


@agents_router.post(
    "/{agent_id}/batch-runs",
    status_code=status.HTTP_201_CREATED,
    summary="Create and start a batch run",
    response_model=BatchRunResponse,
)
async def create_batch_run(
    agent_id: str,
    body: BatchRunCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:batch:{current_user.id}", limit=5, window_seconds=60)

    ctx = await _get_preflight_context(agent_id, current_user, db, sample_task=body.tasks[0])

    _require_plan(ctx)

    # A batch runs unattended: nobody is there to approve a tool call or a step.
    agent = ctx["agent"]
    if (agent.approval_config or {}).get("enabled") or has_approval_step(agent.pipeline):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "BATCH_NEEDS_NO_APPROVAL",
                    "message": "A batch runs unattended, and this agent waits for a person's approval. "
                               "Turn approval off for it, or run its tasks one at a time."},
        )
    allowed = batch_runner.max_concurrency(ctx["effective_tier"])
    if body.concurrency > allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "CONCURRENCY_TOO_HIGH",
                    "message": f"Your plan runs up to {allowed} tasks of a batch at a time"},
        )

    await _require_room(db, current_user.id)
    total_tasks = len(body.tasks)
    _require_credits(ctx, total_tasks)

    # Create batch
    batch = BatchRun(
        agent_id=agent_id,
        user_id=current_user.id,
        status=BatchRunStatus.PENDING,
        total_count=total_tasks,
        concurrency=body.concurrency,
    )
    db.add(batch)
    await db.flush()

    # Create items in bulk
    items = [
        BatchRunItem(batch_id=batch.id, position=i, task=task, status=BatchItemStatus.PENDING)
        for i, task in enumerate(body.tasks)
    ]
    db.add_all(items)

    await db.commit()
    await db.refresh(batch)

    await _start(batch.id)
    logger.info("batch_created user=%s agent=%s batch=%s tasks=%d", current_user.id, agent_id, batch.id, total_tasks)

    return {
        "status": "success",
        "data": BatchRunOut.model_validate(batch).model_dump(),
    }


@batch_router.get("", summary="List batch runs", response_model=BatchRunListResponse)
async def list_batch_runs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    agent_id: str | None = None,
) -> dict:
    query = select(BatchRun).where(BatchRun.user_id == current_user.id)
    if agent_id:
        query = query.where(BatchRun.agent_id == agent_id)
    query = query.order_by(BatchRun.created_at.desc()).limit(50)

    result = await db.execute(query)
    batches = result.scalars().all()

    return {
        "status": "success",
        "data": [BatchRunOut.model_validate(b).model_dump() for b in batches],
    }


@batch_router.get("/{batch_id}", summary="Get batch run details", response_model=BatchRunDetailResponse)
async def get_batch_run(
    batch_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(BatchRun).where(and_(BatchRun.id == batch_id, BatchRun.user_id == current_user.id))
    )
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BATCH_NOT_FOUND", "message": "Batch run not found"},
        )

    items_result = await db.execute(
        select(BatchRunItem, Run.result)
        .outerjoin(Run, Run.id == BatchRunItem.run_id)
        .where(BatchRunItem.batch_id == batch_id)
        .order_by(BatchRunItem.position)
    )

    items = []
    for item, run_result in items_result:
        item_data = BatchRunItemOut.model_validate(item).model_dump()
        item_data["result"] = run_result
        items.append(item_data)

    data = BatchRunOut.model_validate(batch).model_dump()
    data["items"] = items

    return {"status": "success", "data": data}


@batch_router.post("/{batch_id}/cancel", summary="Cancel remaining batch items", response_model=BatchRunResponse)
async def cancel_batch_run(
    batch_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # The batch's row is locked first — as handing out items does — so an item
    # is either cancelled here or handed out there, never both.
    result = await db.execute(
        select(BatchRun).where(and_(BatchRun.id == batch_id, BatchRun.user_id == current_user.id)).with_for_update()
    )
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BATCH_NOT_FOUND", "message": "Batch run not found"},
        )

    if batch.status in (BatchRunStatus.COMPLETED, BatchRunStatus.CANCELLED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "BATCH_ALREADY_DONE", "message": "Batch is already completed or cancelled"},
        )

    cancel_result = await db.execute(
        update(BatchRunItem)
        .where(and_(BatchRunItem.batch_id == batch_id, BatchRunItem.status == BatchItemStatus.PENDING))
        .values(status=BatchItemStatus.CANCELLED)
    )
    cancelled = cancel_result.rowcount

    batch.cancelled_count += cancelled
    batch.status = BatchRunStatus.CANCELLED
    # Tasks already running finish (and are counted); the batch is closed when
    # the last of them ends — now, if there are none.
    still_running = (await db.execute(
        select(func.count()).select_from(BatchRunItem).where(
            BatchRunItem.batch_id == batch_id, BatchRunItem.status == BatchItemStatus.RUNNING)
    )).scalar_one()
    if still_running == 0:
        batch.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(batch)

    logger.info("batch_cancelled user=%s batch=%s cancelled=%d", current_user.id, batch_id, cancelled)

    return {
        "status": "success",
        "data": BatchRunOut.model_validate(batch).model_dump(),
    }


async def _reopen(
    db: AsyncSession, batch: BatchRun, current_user: User, *, tasks: int,
) -> None:
    """The checks a batch passes before it gets going again, then RUNNING."""
    ctx = await _get_preflight_context(batch.agent_id, current_user, db)
    _require_plan(ctx)
    await _require_room(db, current_user.id)
    _require_credits(ctx, tasks)
    batch.status = BatchRunStatus.RUNNING
    batch.stop_reason = None
    batch.completed_at = None


@batch_router.post("/{batch_id}/resume", summary="Continue a stopped batch", response_model=BatchRunResponse)
async def resume_batch_run(
    batch_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A batch that stopped (out of credits, …) runs the tasks it still has pending."""
    await check_rate_limit(f"rl:batch_retry:{current_user.id}", limit=10, window_seconds=60)
    batch = await _owned_batch(db, batch_id, current_user.id, lock=True)
    if batch.status != BatchRunStatus.STOPPED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "BATCH_NOT_STOPPED", "message": "Only a stopped batch can be resumed"},
        )
    pending = (await db.execute(
        select(func.count()).select_from(BatchRunItem).where(
            BatchRunItem.batch_id == batch_id, BatchRunItem.status == BatchItemStatus.PENDING)
    )).scalar_one()
    await _reopen(db, batch, current_user, tasks=pending)
    await db.commit()
    await db.refresh(batch)
    await _start(batch.id)
    logger.info("batch_resumed user=%s batch=%s pending=%d", current_user.id, batch_id, pending)
    return {"status": "success", "data": BatchRunOut.model_validate(batch).model_dump()}


@batch_router.post("/{batch_id}/retry", summary="Run the failed tasks of a batch again", response_model=BatchRunResponse)
async def retry_batch_run(
    batch_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Tasks that ended in an error or a timeout run once more, each as a new
    run that is paid for like any other. Their earlier runs stay in the history."""
    await check_rate_limit(f"rl:batch_retry:{current_user.id}", limit=10, window_seconds=60)
    batch = await _owned_batch(db, batch_id, current_user.id, lock=True)
    if batch.status not in (BatchRunStatus.COMPLETED, BatchRunStatus.STOPPED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "BATCH_NOT_FINISHED", "message": "Wait for the batch to finish before retrying its failed tasks"},
        )
    failed = [BatchItemStatus.ERROR, BatchItemStatus.TIMEOUT]
    to_retry = (await db.execute(
        select(func.count()).select_from(BatchRunItem).where(
            BatchRunItem.batch_id == batch_id, BatchRunItem.status.in_(failed))
    )).scalar_one()
    if to_retry == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NOTHING_TO_RETRY", "message": "This batch has no failed tasks"},
        )
    pending = (await db.execute(
        select(func.count()).select_from(BatchRunItem).where(
            BatchRunItem.batch_id == batch_id, BatchRunItem.status == BatchItemStatus.PENDING)
    )).scalar_one()
    await _reopen(db, batch, current_user, tasks=to_retry + pending)
    # A new attempt is a new run (its id comes from the item and the attempt).
    await db.execute(
        update(BatchRunItem)
        .where(BatchRunItem.batch_id == batch_id, BatchRunItem.status.in_(failed))
        .values(status=BatchItemStatus.PENDING, attempt=BatchRunItem.attempt + 1, error=None)
    )
    batch.failed_count = max(0, batch.failed_count - to_retry)
    await db.commit()
    await db.refresh(batch)
    await _start(batch.id)
    logger.info("batch_retry user=%s batch=%s tasks=%d", current_user.id, batch_id, to_retry)
    return {"status": "success", "data": BatchRunOut.model_validate(batch).model_dump()}


@batch_router.get("/{batch_id}/export", summary="Export batch results as JSON")
async def export_batch_run(
    batch_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(BatchRun).where(and_(BatchRun.id == batch_id, BatchRun.user_id == current_user.id))
    )
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BATCH_NOT_FOUND", "message": "Batch run not found"},
        )

    items_result = await db.execute(
        select(BatchRunItem.position, BatchRunItem.task, BatchRunItem.status, BatchRunItem.error, Run.result)
        .outerjoin(Run, Run.id == BatchRunItem.run_id)
        .where(BatchRunItem.batch_id == batch_id)
        .order_by(BatchRunItem.position)
    )

    rows = [
        {"position": pos, "task": task, "status": s, "result": res, "error": err}
        for pos, task, s, err, res in items_result
    ]

    return {
        "status": "success",
        "data": {
            "batch_id": batch.id,
            "agent_id": batch.agent_id,
            "status": batch.status,
            "total": batch.total_count,
            "completed": batch.completed_count,
            "failed": batch.failed_count,
            "items": rows,
        },
    }
