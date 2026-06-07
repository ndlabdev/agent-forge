import logging
import uuid as _uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, insert, or_, select, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent
from app.core.database import get_db
from app.core.rate_limit import (
    dataset_create_rate_limit,
    dataset_delete_rate_limit,
    dataset_runs_add_rate_limit,
    dataset_runs_remove_rate_limit,
    dataset_update_rate_limit,
    fine_tune_apply_rate_limit,
    fine_tune_cancel_rate_limit,
    fine_tune_job_rate_limit,
    rated_runs_list_rate_limit,
)
from app.models.fine_tune import (
    FineTuneDataset,
    FineTuneDatasetRun,
    FineTuneJob,
    FineTuneStatus,
)
from app.models.run import Run, RunStatus
from app.utils.pagination import decode_cursor, encode_cursor
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.schemas.fine_tune import (
    DatasetCreate,
    DatasetOut,
    DatasetRunAdd,
    DatasetUpdate,
    FineTuneJobCreate,
    FineTuneJobOut,
)

logger = logging.getLogger(__name__)

datasets_router = APIRouter()
jobs_router = APIRouter()


async def _safe_commit(db: AsyncSession) -> None:
    """Commit and convert DB integrity errors to safe HTTP responses."""
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        logger.warning("DB integrity error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "CONFLICT", "message": "Operation conflicts with existing data"},
        ) from None


# ── Datasets ────────────────────────────────────────────────────


@datasets_router.post(
    "/{agent_id}/fine-tune/datasets",
    status_code=status.HTTP_201_CREATED,
    summary="Create a fine-tune dataset for an agent",
)
async def create_dataset(
    agent_id: str,
    body: DatasetCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(dataset_create_rate_limit),
) -> dict:
    if current_user.tier != "business":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Fine-tuning requires a Business plan.",
        )

    await get_owned_agent(agent_id, current_user.id, db)

    dataset = FineTuneDataset(
        agent_id=agent_id,
        user_id=current_user.id,
        name=body.name,
        description=body.description,
    )
    db.add(dataset)
    await _safe_commit(db)
    await db.refresh(dataset)

    return {"status": "success", "data": DatasetOut.model_validate(dataset).model_dump()}


@datasets_router.get(
    "/{agent_id}/fine-tune/datasets",
    summary="List fine-tune datasets for an agent",
)
async def list_datasets(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(FineTuneDataset)
        .where(and_(FineTuneDataset.agent_id == agent_id, FineTuneDataset.user_id == current_user.id))
        .order_by(FineTuneDataset.created_at.desc())
        .limit(100)
    )
    datasets = result.scalars().all()

    return {
        "status": "success",
        "data": [DatasetOut.model_validate(d).model_dump() for d in datasets],
    }


@datasets_router.get(
    "/{agent_id}/fine-tune/datasets/{dataset_id}",
    summary="Get a fine-tune dataset",
)
async def get_dataset(
    agent_id: str,
    dataset_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    dataset = await _get_user_dataset(db, dataset_id, current_user.id)
    return {"status": "success", "data": DatasetOut.model_validate(dataset).model_dump()}


@datasets_router.patch(
    "/{agent_id}/fine-tune/datasets/{dataset_id}",
    summary="Update a fine-tune dataset",
)
async def update_dataset(
    agent_id: str,
    dataset_id: str,
    body: DatasetUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(dataset_update_rate_limit),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    dataset = await _get_user_dataset(db, dataset_id, current_user.id)

    update_data = body.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(dataset, key, value)

    await _safe_commit(db)
    await db.refresh(dataset)

    return {"status": "success", "data": DatasetOut.model_validate(dataset).model_dump()}


@datasets_router.delete(
    "/{agent_id}/fine-tune/datasets/{dataset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a fine-tune dataset",
)
async def delete_dataset(
    agent_id: str,
    dataset_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(dataset_delete_rate_limit),
) -> None:
    await get_owned_agent(agent_id, current_user.id, db)

    dataset = await _get_user_dataset(db, dataset_id, current_user.id)

    await db.delete(dataset)
    await _safe_commit(db)


# ── Dataset Runs (add/remove runs from dataset) ─────────────────


@datasets_router.post(
    "/{agent_id}/fine-tune/datasets/{dataset_id}/runs",
    status_code=status.HTTP_201_CREATED,
    summary="Add runs to a fine-tune dataset",
)
async def add_runs_to_dataset(
    agent_id: str,
    dataset_id: str,
    body: DatasetRunAdd,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(dataset_runs_add_rate_limit),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)
    dataset = await _get_user_dataset(db, dataset_id, current_user.id)

    # Validate runs: must belong to user, same agent, terminal status, positively rated
    valid_runs = await db.execute(
        select(Run.id).where(
            Run.id.in_(body.run_ids),
            Run.user_id == current_user.id,
            Run.agent_id == agent_id,
            Run.status.in_(RunStatus.TERMINAL),
            Run.rating == 1,
        )
    )
    valid_ids = {row[0] for row in valid_runs.all()}

    if not valid_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "NO_VALID_RUNS",
                "message": "No valid runs found. Runs must be completed, belong to this agent, and have a positive rating.",
            },
        )

    # Check for existing associations to avoid duplicates
    existing = await db.execute(
        select(FineTuneDatasetRun.run_id).where(
            FineTuneDatasetRun.dataset_id == dataset_id,
            FineTuneDatasetRun.run_id.in_(valid_ids),
        )
    )
    existing_ids = {row[0] for row in existing.all()}
    new_ids = valid_ids - existing_ids

    if new_ids:
        await db.execute(
            insert(FineTuneDatasetRun),
            [
                {"id": str(_uuid.uuid4()), "dataset_id": dataset_id, "run_id": rid}
                for rid in new_ids
            ],
        )

    # Update run_count
    if new_ids:
        dataset.run_count = dataset.run_count + len(new_ids)

    await _safe_commit(db)

    return {
        "status": "success",
        "data": {
            "added": len(new_ids),
            "skipped_duplicate": len(existing_ids),
            "skipped_invalid": len(body.run_ids) - len(valid_ids),
        },
    }


@datasets_router.get(
    "/{agent_id}/fine-tune/datasets/{dataset_id}/runs",
    summary="List runs in a fine-tune dataset",
)
async def list_dataset_runs(
    agent_id: str,
    dataset_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)
    await _get_user_dataset(db, dataset_id, current_user.id)

    result = await db.execute(
        select(
            FineTuneDatasetRun.id,
            FineTuneDatasetRun.dataset_id,
            FineTuneDatasetRun.run_id,
            FineTuneDatasetRun.created_at,
            Run.task,
            Run.model_used,
        )
        .outerjoin(Run, FineTuneDatasetRun.run_id == Run.id)
        .where(FineTuneDatasetRun.dataset_id == dataset_id)
        .order_by(FineTuneDatasetRun.created_at.desc())
        .limit(limit)
    )
    rows = result.all()

    return {
        "status": "success",
        "data": [
            {
                "id": r.id,
                "dataset_id": r.dataset_id,
                "run_id": r.run_id,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "task": (r.task[:200] if r.task else None),
                "model_used": r.model_used,
            }
            for r in rows
        ],
    }


@datasets_router.delete(
    "/{agent_id}/fine-tune/datasets/{dataset_id}/runs/{run_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a run from a fine-tune dataset",
)
async def remove_run_from_dataset(
    agent_id: str,
    dataset_id: str,
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(dataset_runs_remove_rate_limit),
) -> None:
    await get_owned_agent(agent_id, current_user.id, db)
    dataset = await _get_user_dataset(db, dataset_id, current_user.id)

    result = await db.execute(
        delete(FineTuneDatasetRun).where(
            FineTuneDatasetRun.dataset_id == dataset_id,
            FineTuneDatasetRun.run_id == run_id,
        ).returning(FineTuneDatasetRun.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_IN_DATASET", "message": "Run not found in this dataset"},
        )

    dataset.run_count = max(0, dataset.run_count - 1)
    await _safe_commit(db)


# ── Fine-tune Jobs ───────────────────────────────────────────────


@jobs_router.post(
    "/{agent_id}/fine-tune/jobs",
    status_code=status.HTTP_201_CREATED,
    summary="Start a fine-tune job",
)
async def create_fine_tune_job(
    agent_id: str,
    body: FineTuneJobCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(fine_tune_job_rate_limit),
) -> dict:
    if current_user.tier != "business":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Fine-tuning requires a Business plan.",
        )

    await get_owned_agent(agent_id, current_user.id, db)

    # Validate prerequisites sequentially — async session is not concurrency-safe
    byok_result = await db.execute(
        select(UserApiKey.id).where(
            UserApiKey.user_id == current_user.id,
            UserApiKey.provider == "openai",
            UserApiKey.is_active == True,  # noqa: E712
        ).limit(1)
    )
    dataset_result = await db.execute(
        select(FineTuneDataset).where(
            FineTuneDataset.id == body.dataset_id,
            FineTuneDataset.user_id == current_user.id,
        )
    )
    active_count = await db.execute(
        select(func.count()).select_from(FineTuneJob).where(
            FineTuneJob.agent_id == agent_id,
            FineTuneJob.status.in_(FineTuneStatus.ACTIVE),
        )
    )

    # Verify user has an OpenAI BYOK key
    if not byok_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "BYOK_REQUIRED",
                "message": "Fine-tuning requires your own OpenAI API key. Add one in Settings → API Keys.",
            },
        )

    # Verify dataset exists and has enough runs
    dataset = dataset_result.scalar_one_or_none()
    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DATASET_NOT_FOUND", "message": "Dataset not found"},
        )
    if dataset.run_count < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INSUFFICIENT_RUNS",
                "message": f"Dataset needs at least 10 runs for fine-tuning. Current: {dataset.run_count}.",
            },
        )

    # Check for active fine-tune jobs on this agent
    if (active_count.scalar() or 0) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "JOB_ALREADY_ACTIVE",
                "message": "This agent already has an active fine-tune job. Wait for it to complete.",
            },
        )

    job = FineTuneJob(
        agent_id=agent_id,
        user_id=current_user.id,
        dataset_id=body.dataset_id,
        base_model=body.base_model,
        epochs=body.epochs,
        run_count=dataset.run_count,
    )
    db.add(job)
    await _safe_commit(db)
    await db.refresh(job)

    # Dispatch Celery task to upload training file and start OpenAI fine-tune
    from app.workers.tasks import start_fine_tune_task
    start_fine_tune_task.delay(job.id)

    return {"status": "success", "data": FineTuneJobOut.model_validate(job).model_dump()}


@jobs_router.get(
    "/{agent_id}/fine-tune/jobs",
    summary="List fine-tune jobs for an agent",
)
async def list_fine_tune_jobs(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(FineTuneJob)
        .where(and_(FineTuneJob.agent_id == agent_id, FineTuneJob.user_id == current_user.id))
        .order_by(FineTuneJob.created_at.desc())
        .limit(50)
    )
    jobs = result.scalars().all()

    return {
        "status": "success",
        "data": [FineTuneJobOut.model_validate(j).model_dump() for j in jobs],
    }


@jobs_router.get(
    "/{agent_id}/fine-tune/jobs/{job_id}",
    summary="Get fine-tune job details",
)
async def get_fine_tune_job(
    agent_id: str,
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(FineTuneJob).where(
            FineTuneJob.id == job_id,
            FineTuneJob.user_id == current_user.id,
        )
    )
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND", "message": "Fine-tune job not found"},
        )

    return {"status": "success", "data": FineTuneJobOut.model_validate(job).model_dump()}


@jobs_router.post(
    "/{agent_id}/fine-tune/jobs/{job_id}/cancel",
    summary="Cancel a fine-tune job",
)
async def cancel_fine_tune_job(
    agent_id: str,
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(fine_tune_cancel_rate_limit),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    job_result = await db.execute(
        select(FineTuneJob).where(
            FineTuneJob.id == job_id,
            FineTuneJob.user_id == current_user.id,
        )
    )
    job = job_result.scalar_one_or_none()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND", "message": "Fine-tune job not found"},
        )

    if job.status not in FineTuneStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "JOB_NOT_ACTIVE", "message": "Job is not active and cannot be cancelled"},
        )

    # Cancel on OpenAI if we have a job ID
    if job.openai_job_id:
        try:
            from app.utils.crypto import decrypt_api_key
            byok = await db.execute(
                select(UserApiKey).where(
                    UserApiKey.user_id == current_user.id,
                    UserApiKey.provider == "openai",
                    UserApiKey.is_active == True,  # noqa: E712
                ).limit(1)
            )
            byok_key = byok.scalar_one_or_none()
            if byok_key:
                import openai
                client = openai.AsyncOpenAI(api_key=decrypt_api_key(byok_key.encrypted_key))
                await client.fine_tuning.jobs.cancel(job.openai_job_id)
        except Exception:
            logger.warning(
                "Failed to cancel OpenAI fine-tune job %s", job.openai_job_id, exc_info=True,
            )

    job.status = FineTuneStatus.CANCELLED
    await _safe_commit(db)
    await db.refresh(job)

    return {"status": "success", "data": FineTuneJobOut.model_validate(job).model_dump()}


@jobs_router.post(
    "/{agent_id}/fine-tune/jobs/{job_id}/apply",
    summary="Apply a fine-tuned model to the agent",
)
async def apply_fine_tuned_model(
    agent_id: str,
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(fine_tune_apply_rate_limit),
) -> dict:
    # Business-only — mirrors the create-dataset/create-job gates so a user who
    # built a job while on Business and then downgraded can't newly apply it.
    if current_user.tier != "business":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "UPGRADE_REQUIRED", "message": "Fine-tuning requires a Business plan."},
        )

    agent = await get_owned_agent(agent_id, current_user.id, db)

    job_result = await db.execute(
        select(FineTuneJob).where(
            FineTuneJob.id == job_id,
            FineTuneJob.user_id == current_user.id,
        )
    )

    job = job_result.scalar_one_or_none()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND", "message": "Fine-tune job not found"},
        )

    if job.status != FineTuneStatus.SUCCEEDED or not job.openai_model_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "JOB_NOT_SUCCEEDED", "message": "Only succeeded jobs with a model ID can be applied"},
        )

    if len(job.openai_model_id) > 200:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "MODEL_ID_TOO_LONG", "message": "Fine-tuned model ID exceeds maximum length"},
        )

    agent.model_preference = job.openai_model_id
    await _safe_commit(db)

    return {
        "status": "success",
        "data": {"model_id": job.openai_model_id, "message": "Fine-tuned model applied to agent"},
    }


# ── Rated runs listing (for dataset building) ────────────────────


@datasets_router.get(
    "/{agent_id}/fine-tune/rated-runs",
    summary="List positively-rated runs available for fine-tuning",
)
async def list_rated_runs(
    agent_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None, max_length=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(rated_runs_list_rate_limit),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    query = (
        select(Run.id, Run.task, Run.status, Run.rating, Run.model_used, Run.created_at)
        .where(
            Run.agent_id == agent_id,
            Run.user_id == current_user.id,
            Run.rating == 1,
            Run.status.in_(RunStatus.TERMINAL),
        )
        .order_by(Run.created_at.desc(), Run.id.desc())
    )

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Run.created_at < cursor_ts,
                and_(Run.created_at == cursor_ts, Run.id < cursor_id),
            )
        )

    result = await db.execute(query.limit(limit + 1))
    rows = result.all()

    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = encode_cursor(items[-1].created_at, items[-1].id) if has_more and items else None

    return {
        "status": "success",
        "data": [
            {
                "id": r.id,
                "task": r.task[:200],
                "status": r.status,
                "rating": r.rating,
                "model_used": r.model_used,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in items
        ],
        "meta": {"next_cursor": next_cursor},
    }


# ── Helpers ──────────────────────────────────────────────────────


async def _get_user_dataset(db: AsyncSession, dataset_id: str, user_id: str) -> FineTuneDataset:
    result = await db.execute(
        select(FineTuneDataset).where(
            FineTuneDataset.id == dataset_id,
            FineTuneDataset.user_id == user_id,
        )
    )
    dataset = result.scalar_one_or_none()
    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DATASET_NOT_FOUND", "message": "Dataset not found"},
        )
    return dataset
