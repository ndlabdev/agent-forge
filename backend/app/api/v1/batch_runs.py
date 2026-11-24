import asyncio
import json
import logging
import math
from typing import Any, AsyncIterator, Literal
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, select, func, true, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.api.deps import get_owned_agent, require_scope
from app.core.agent_access import Access
from app.core import batch_table, key_scope, run_cost
from app.core.database import get_db
from app.core.llm_router import get_models
from app.core.rate_limit import check_rate_limit
from app.models.agent import Agent
from app.models.batch_run import BatchItemStatus, BatchRun, BatchRunItem, BatchRunStatus
from app.models.organization import Organization
from app.models.run import Run
from app.models.user import User
from app.schemas.batch_run import BatchEstimateRequest, BatchRunCreate, BatchRunOut, BatchRunItemOut
from app.schemas.responses import BatchRunResponse, BatchRunDetailResponse, BatchRunListResponse, BatchRunEstimateResponse
from app.schemas.pipeline import has_approval_step
from app.workers import batch_runner
from app.workers.tasks import advance_batch_task

logger = logging.getLogger(__name__)

agents_router = APIRouter()
batch_router = APIRouter()


async def _get_preflight_context(agent_id: str, current_user: User, db: AsyncSession, sample_task: str = "sample") -> dict:
    """Shared preflight: get agent, org tier, model, credit cost, BYOK status."""
    agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)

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
        "row_credits": run_cost.list_row_credits(agent, cost, db_models=db_models),
        "priced_by_use": not agent.pipeline,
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


def _list_credits(ctx: dict, rows: int) -> int:
    """What *rows* rows are expected to come to: the next whole credit."""
    return math.ceil(round(ctx["row_credits"] * rows, 4))


def _require_credits(ctx: dict, tasks: int) -> None:
    total_cost = _list_credits(ctx, tasks)
    if not ctx["has_byok"] and ctx["available_credits"] < total_cost:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "INSUFFICIENT_CREDITS",
                "message": f"Need about {total_cost} credits for {tasks} rows",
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


def _in_key_scope():
    """Batches of agents the request's API key reaches (any, signed in)."""
    if key_scope.current() is None:
        return true()
    return BatchRun.agent_id.in_(select(Agent.id).where(key_scope.agents_sql()))


async def _owned_batch(db: AsyncSession, batch_id: str, user_id: str, *, lock: bool = False) -> BatchRun:
    query = select(BatchRun).where(and_(BatchRun.id == batch_id, BatchRun.user_id == user_id, _in_key_scope()))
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
    body: BatchEstimateRequest,
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ctx = await _get_preflight_context(agent_id, current_user, db)
    total_tasks = body.task_count
    total_credits = _list_credits(ctx, total_tasks)
    settings = get_settings()

    return {
        "status": "success",
        "data": {
            "total_tasks": total_tasks,
            # Whole credits, at least 1 (kept for API callers); credits_per_row is the figure used.
            "credit_cost_per_task": math.ceil(ctx["row_credits"]),
            "credits_per_row": ctx["row_credits"],
            # To price it from rows that were tried: row_credits + cost / credit_value each.
            "row_credits": settings.LIST_ROW_CREDITS if ctx["priced_by_use"] and not ctx["has_byok"] else None,
            "credit_value_usd": settings.CREDIT_VALUE_USD,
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
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:batch:{current_user.id}", limit=5, window_seconds=60)

    # A table: every row's task is made here, from the template — the request
    # is refused as a whole if one row can't be used.
    rows: list[dict[str, str] | None]
    if body.tasks is not None:
        tasks, rows, columns = body.tasks, [None] * len(body.tasks), None
    else:
        try:
            columns = batch_table.clean_columns(body.columns or [])
            made = batch_table.tasks_from_rows(body.template or "", columns, body.rows or [])
        except batch_table.TableError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"code": "INVALID_BATCH_TABLE", "message": str(exc)},
            )
        rows, tasks = [row for row, _ in made], [task for _, task in made]
    to_run = sum(1 for task in tasks if task is not None)

    ctx = await _get_preflight_context(agent_id, current_user, db, sample_task=next(t for t in tasks if t))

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
    total_tasks = len(tasks)
    _require_credits(ctx, to_run)

    # Create batch
    batch = BatchRun(
        agent_id=agent_id,
        user_id=current_user.id,
        status=BatchRunStatus.PENDING,
        total_count=total_tasks,
        concurrency=body.concurrency,
        task_template=body.template.strip() if body.template else None,
        columns=columns,
        skipped_count=total_tasks - to_run,
    )
    db.add(batch)
    await db.flush()

    # Create items in bulk
    items = [
        BatchRunItem(batch_id=batch.id, position=i, task=task or "", data=row,
                     status=BatchItemStatus.PENDING if task else BatchItemStatus.SKIPPED)
        for i, (task, row) in enumerate(zip(tasks, rows))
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
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
    agent_id: str | None = None,
) -> dict:
    query = select(BatchRun).where(BatchRun.user_id == current_user.id, _in_key_scope())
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
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(BatchRun).where(and_(BatchRun.id == batch_id, BatchRun.user_id == current_user.id, _in_key_scope()))
    )
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BATCH_NOT_FOUND", "message": "Batch run not found"},
        )

    # Its tasks are read a page at a time from /items: this stays small enough to poll.
    data = BatchRunOut.model_validate(batch).model_dump()

    return {"status": "success", "data": data}


@batch_router.post("/{batch_id}/cancel", summary="Cancel remaining batch items", response_model=BatchRunResponse)
async def cancel_batch_run(
    batch_id: str,
    current_user: User = Depends(require_scope("runs:create")),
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
    current_user: User = Depends(require_scope("runs:create")),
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
    current_user: User = Depends(require_scope("runs:create")),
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


# How much of a task's result the list of items carries; the whole of it is
# on the run's page and in an export.
_RESULT_PREVIEW = 300
_EXPORT_PAGE = 200


def _output_preview(output: Any) -> dict[str, Any] | None:
    """A structured answer's top-level fields for the results table — each
    value cut like the result is; the whole of it is in an export."""
    if not isinstance(output, dict):
        return None
    shown: dict[str, Any] = {}
    for key, value in list(output.items())[:30]:
        if value is None or isinstance(value, (bool, int, float)):
            shown[str(key)] = value
        else:
            text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            shown[str(key)] = text[:_RESULT_PREVIEW]
    return shown


@batch_router.get("/{batch_id}/items", summary="List the tasks of a batch, a page at a time")
async def list_batch_items(
    batch_id: str,
    after: int = Query(default=-1, ge=-1, description="Position of the last item already fetched"),
    limit: int = Query(default=100, ge=1, le=200),
    item_status: Literal["pending", "running", "success", "error", "timeout", "cancelled", "skipped", "empty"] | None = Query(
        default=None, alias="status", description="'empty': the rows that finished with nothing in their answer"),
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _owned_batch(db, batch_id, current_user.id)
    query = (
        select(BatchRunItem, func.left(Run.result, _RESULT_PREVIEW).label("result"), Run.output)
        .outerjoin(Run, Run.id == BatchRunItem.run_id)
        .where(BatchRunItem.batch_id == batch_id, BatchRunItem.position > after)
    )
    if item_status == "empty":
        query = query.where(BatchRunItem.status == BatchItemStatus.SUCCESS, BatchRunItem.empty.is_(True))
    elif item_status:
        query = query.where(BatchRunItem.status == item_status)
    rows = (await db.execute(query.order_by(BatchRunItem.position).limit(limit + 1))).all()
    page = rows[:limit]
    items = []
    for item, result, output in page:
        data = BatchRunItemOut.model_validate(item).model_dump()
        # A task waiting to run again still points at its earlier run: that result is not this attempt's.
        succeeded = item.status == BatchItemStatus.SUCCESS
        data["result"] = result if succeeded else None
        data["output"] = _output_preview(output) if succeeded else None
        items.append(data)
    return {
        "status": "success",
        "data": items,
        "meta": {"next_after": page[-1][0].position if len(rows) > limit else None},
    }


def _export_session() -> Any:
    """A session of its own for a streamed export: the request's session is
    closed by the time the body is being sent."""
    from app.core.database import AsyncSessionFactory
    return AsyncSessionFactory()


async def _export_rows(batch_id: str) -> AsyncIterator[tuple[BatchRunItem, str | None, dict | None]]:
    """Every item with its run's result and structured output, read a page at a time."""
    after = -1
    while True:
        async with _export_session() as db:
            page = (await db.execute(
                select(BatchRunItem, Run.result, Run.output)
                .outerjoin(Run, Run.id == BatchRunItem.run_id)
                .where(BatchRunItem.batch_id == batch_id, BatchRunItem.position > after)
                .order_by(BatchRunItem.position).limit(_EXPORT_PAGE)
            )).all()
        for item, result, output in page:
            succeeded = item.status == BatchItemStatus.SUCCESS
            yield item, (result if succeeded else None), (output if succeeded else None)
        if len(page) < _EXPORT_PAGE:
            return
        after = page[-1][0].position


@batch_router.get("/{batch_id}/export", summary="Download the results of a batch (CSV or JSON)")
async def export_batch_run(
    batch_id: str,
    format: Literal["csv", "json"] = Query(default="json"),
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    batch = await _owned_batch(db, batch_id, current_user.id)
    # An agent with an output schema: each top-level field gets a column of its own.
    schema = (await db.execute(select(Agent.output_schema).where(Agent.id == batch.agent_id))).scalar_one_or_none()
    # (In name order: the stored schema doesn't keep the order its fields were written in.)
    fields = sorted(((schema or {}).get("properties") or {}).keys())[:50]
    columns = list(batch.columns or [])
    summary = {
        "batch_id": batch.id, "agent_id": batch.agent_id, "status": batch.status,
        "total": batch.total_count, "completed": batch.completed_count, "failed": batch.failed_count,
        "cancelled": batch.cancelled_count,
    }

    async def as_csv() -> AsyncIterator[str]:
        yield "\ufeff"  # so a spreadsheet reads it as UTF-8
        head = (columns or ["task"]) + ["status", "result"] + [f"output.{name}" for name in fields] + ["error"]
        yield batch_table.csv_line(head)
        async for item, result, output in _export_rows(batch.id):
            source = [(item.data or {}).get(name, "") for name in columns] if columns else [item.task]
            shown = "nothing found" if item.status == BatchItemStatus.SUCCESS and item.empty else item.status
            yield batch_table.csv_line(
                source + [shown, result] + [(output or {}).get(name) for name in fields] + [item.error])

    async def as_json() -> AsyncIterator[str]:
        yield json.dumps(summary, ensure_ascii=False)[:-1] + ', "items": ['
        first = True
        async for item, result, output in _export_rows(batch.id):
            row = {"position": item.position, "task": item.task, "data": item.data, "status": item.status,
                   "nothing_found": bool(item.empty), "result": result, "output": output, "error": item.error}
            yield ("" if first else ", ") + json.dumps(row, ensure_ascii=False)
            first = False
        yield "]}"

    # The file's name is ours — never taken from the batch's data.
    name = f"batch-{batch.id[:8]}.{format}"
    return StreamingResponse(
        as_csv() if format == "csv" else as_json(),
        media_type="text/csv; charset=utf-8" if format == "csv" else "application/json",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Content-Type-Options": "nosniff",
                 "Cache-Control": "no-store"},
    )


@batch_router.delete("/{batch_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a batch and its rows")
async def delete_batch_run(
    batch_id: str,
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Removes the batch, its tasks and the rows they were made from. The runs
    it made stay in the run history."""
    batch = await _owned_batch(db, batch_id, current_user.id, lock=True)
    running = (await db.execute(
        select(func.count()).select_from(BatchRunItem).where(
            BatchRunItem.batch_id == batch_id, BatchRunItem.status == BatchItemStatus.RUNNING)
    )).scalar_one()
    if batch.status in BatchRunStatus.ACTIVE or running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "BATCH_STILL_RUNNING", "message": "Cancel the batch and let its running tasks finish first"},
        )
    await db.delete(batch)
    await db.commit()
    logger.info("batch_deleted user=%s batch=%s", current_user.id, batch_id)
