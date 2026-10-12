import asyncio
import json
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, WebSocket, status
from sqlalchemy import and_, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_single_step_agent
from app.config import get_settings
from app.core.database import AsyncSessionFactory, get_db
from app.core.rate_limit import (
    ab_test_create_rate_limit,
    ab_test_cancel_rate_limit,
    ab_test_delete_rate_limit,
    ab_test_start_rate_limit,
    ab_test_upload_rate_limit,
)
from app.models.ab_test import ABTest, ABTestRun, ABTestStatus, ABTestVariant
from app.models.user import User
from app.schemas.ab_test import (
    ABTestCreate,
    ABTestDetailOut,
    ABTestOut,
    ABTestRunOut,
    TaskAttachmentOut,
    VariantOut,
)
from app.utils.storage import save_ab_test_upload, delete_ab_test_files, resolve_path

logger = logging.getLogger(__name__)

router = APIRouter()


async def _safe_commit(db: AsyncSession) -> None:
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        logger.warning("DB integrity error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "CONFLICT", "message": "Operation conflicts with existing data"},
        ) from None


# ── CRUD ─────────────────────────────────────────────────────


@router.post(
    "/{agent_id}/ab-tests",
    status_code=status.HTTP_201_CREATED,
    summary="Create an A/B test with variants and tasks",
)
async def create_ab_test(
    agent_id: str,
    body: ABTestCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(ab_test_create_rate_limit),
) -> dict:
    if current_user.tier == "free":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This feature requires a Pro or Business plan.",
        )

    await get_single_step_agent(agent_id, current_user.id, db)

    # Serialize concurrent creates on the same agent with a txn-scoped advisory
    # lock so the active-count check + insert below is atomic (two parallel
    # POSTs can't both pass the count and create two active tests).
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
        {"k": f"ab_test:{agent_id}"},
    )
    # Check for active A/B tests on this agent
    active_count_result = await db.execute(
        select(func.count()).select_from(ABTest).where(
            ABTest.agent_id == agent_id,
            ABTest.status.in_(ABTestStatus.ACTIVE),
        )
    )
    if (active_count_result.scalar() or 0) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "TEST_ALREADY_ACTIVE",
                "message": "This agent already has an active A/B test. Wait for it to complete or cancel it.",
            },
        )

    total_runs = len(body.variants) * len(body.tasks)

    test = ABTest(
        agent_id=agent_id,
        user_id=current_user.id,
        name=body.name,
        description=body.description,
        variant_count=len(body.variants),
        task_count=len(body.tasks),
        total_runs=total_runs,
    )
    db.add(test)
    await db.flush()

    # Create variants
    variant_ids: list[str] = []
    for i, var_input in enumerate(body.variants):
        variant = ABTestVariant(
            test_id=test.id,
            name=var_input.name,
            system_prompt=var_input.system_prompt,
            model=var_input.model,
            variant_order=i,
        )
        db.add(variant)
        await db.flush()
        variant_ids.append(variant.id)

    # Create ABTestRun placeholder rows for each variant × task
    for task_idx, task_text in enumerate(body.tasks):
        for vid in variant_ids:
            ab_run = ABTestRun(
                test_id=test.id,
                variant_id=vid,
                task_index=task_idx,
                task_text=task_text,
            )
            db.add(ab_run)

    await _safe_commit(db)
    await db.refresh(test)

    return {"status": "success", "data": ABTestOut.model_validate(test).model_dump()}


@router.get(
    "/{agent_id}/ab-tests",
    summary="List A/B tests for an agent",
)
async def list_ab_tests(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_single_step_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(ABTest)
        .where(and_(ABTest.agent_id == agent_id, ABTest.user_id == current_user.id))
        .order_by(ABTest.created_at.desc())
        .limit(50)
    )
    tests = result.scalars().all()

    return {
        "status": "success",
        "data": [ABTestOut.model_validate(t).model_dump() for t in tests],
    }


@router.get(
    "/{agent_id}/ab-tests/{test_id}",
    summary="Get A/B test details with variants and tasks",
)
async def get_ab_test(
    agent_id: str,
    test_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_single_step_agent(agent_id, current_user.id, db)

    test = await _get_user_test(db, test_id, current_user.id)

    # Load variants
    variants_result = await db.execute(
        select(ABTestVariant)
        .where(ABTestVariant.test_id == test_id)
        .order_by(ABTestVariant.variant_order)
    )
    variants = variants_result.scalars().all()

    # Get unique tasks from ab_test_runs (stored per variant, so get distinct by task_index)
    tasks_result = await db.execute(
        select(ABTestRun.task_text, ABTestRun.task_index)
        .where(ABTestRun.test_id == test_id)
        .distinct(ABTestRun.task_index)
        .order_by(ABTestRun.task_index)
        .limit(20)
    )
    tasks = [row.task_text for row in tasks_result.all()]

    data = ABTestDetailOut.model_validate(test).model_dump()
    data["variants"] = [VariantOut.model_validate(v).model_dump() for v in variants]
    data["tasks"] = tasks
    raw_attachments = test.task_attachments or {}
    data["task_attachments"] = {
        k: [TaskAttachmentOut.model_validate(att).model_dump() for att in v]
        for k, v in raw_attachments.items()
    } if raw_attachments else None

    return {"status": "success", "data": data}


@router.get(
    "/{agent_id}/ab-tests/{test_id}/runs",
    summary="List individual runs for an A/B test",
)
async def list_ab_test_runs(
    agent_id: str,
    test_id: str,
    limit: int = Query(default=100, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_single_step_agent(agent_id, current_user.id, db)
    await _get_user_test(db, test_id, current_user.id)

    result = await db.execute(
        select(ABTestRun)
        .where(ABTestRun.test_id == test_id)
        .order_by(ABTestRun.task_index, ABTestRun.variant_id)
        .limit(limit)
    )
    runs = result.scalars().all()

    return {
        "status": "success",
        "data": [ABTestRunOut.model_validate(r).model_dump() for r in runs],
    }


@router.post(
    "/{agent_id}/ab-tests/{test_id}/start",
    summary="Start running an A/B test",
)
async def start_ab_test(
    agent_id: str,
    test_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(ab_test_start_rate_limit),
) -> dict:
    await get_single_step_agent(agent_id, current_user.id, db)
    test = await _get_user_test(db, test_id, current_user.id)

    if test.status != ABTestStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "TEST_NOT_DRAFT", "message": "Only draft tests can be started"},
        )

    test.status = ABTestStatus.RUNNING
    await _safe_commit(db)
    await db.refresh(test)

    # Dispatch Celery task
    from app.workers.tasks import run_ab_test_task
    await asyncio.to_thread(run_ab_test_task.delay, test.id)

    return {"status": "success", "data": ABTestOut.model_validate(test).model_dump()}


@router.post(
    "/{agent_id}/ab-tests/{test_id}/cancel",
    summary="Cancel a running A/B test",
)
async def cancel_ab_test(
    agent_id: str,
    test_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(ab_test_cancel_rate_limit),
) -> dict:
    await get_single_step_agent(agent_id, current_user.id, db)
    test = await _get_user_test(db, test_id, current_user.id)

    if test.status not in ABTestStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "TEST_NOT_ACTIVE", "message": "Test is not active and cannot be cancelled"},
        )

    test.status = ABTestStatus.CANCELLED
    await _safe_commit(db)
    await db.refresh(test)

    return {"status": "success", "data": ABTestOut.model_validate(test).model_dump()}


@router.post(
    "/{agent_id}/ab-tests/{test_id}/upload",
    status_code=status.HTTP_201_CREATED,
    summary="Upload files for a specific task in an A/B test",
)
async def upload_task_files(
    agent_id: str,
    test_id: str,
    task_index: int = Form(..., ge=0),
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(ab_test_upload_rate_limit),
) -> dict:
    await get_single_step_agent(agent_id, current_user.id, db)
    test = await _get_user_test(db, test_id, current_user.id)

    if test.status != ABTestStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "TEST_NOT_DRAFT", "message": "Can only upload files to draft tests"},
        )

    if task_index >= test.task_count:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_TASK_INDEX", "message": f"Task index must be less than {test.task_count}"},
        )

    settings = get_settings()
    max_files = settings.UPLOAD_MAX_FILES_PER_RUN

    # Check existing attachments for this task
    existing = test.task_attachments or {}
    existing_count = len(existing.get(str(task_index), []))
    if existing_count + len(files) > max_files:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "TOO_MANY_FILES", "message": f"Maximum {max_files} files per task"},
        )

    new_attachments = []
    try:
        for file in files:
            att = await save_ab_test_upload(current_user.id, test_id, task_index, file)
            new_attachments.append(att)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "UPLOAD_ERROR", "message": str(exc)},
        )

    # Update JSONB — merge with existing
    updated = dict(existing)
    task_key = str(task_index)
    updated[task_key] = updated.get(task_key, []) + new_attachments
    test.task_attachments = updated

    await _safe_commit(db)

    return {
        "status": "success",
        "data": [TaskAttachmentOut.model_validate(att).model_dump() for att in new_attachments],
    }


@router.delete(
    "/{agent_id}/ab-tests/{test_id}/tasks/{task_index}/files/{file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a file from an A/B test task",
)
async def delete_task_file(
    agent_id: str,
    test_id: str,
    task_index: int,
    file_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(ab_test_delete_rate_limit),
) -> None:
    await get_single_step_agent(agent_id, current_user.id, db)
    test = await _get_user_test(db, test_id, current_user.id)

    if test.status != ABTestStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "TEST_NOT_DRAFT", "message": "Can only modify files on draft tests"},
        )

    existing = test.task_attachments or {}
    task_key = str(task_index)
    task_files = existing.get(task_key, [])

    found = None
    remaining = []
    for att in task_files:
        if att.get("id") == file_id:
            found = att
        else:
            remaining.append(att)

    if not found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FILE_NOT_FOUND", "message": "File not found"},
        )

    # Delete physical file
    try:
        file_path = resolve_path(found["storage_path"])
        await asyncio.to_thread(file_path.unlink, missing_ok=True)
    except (ValueError, OSError):
        logger.warning(
            "delete_task_file_cleanup_failed test_id=%s file_id=%s",
            test_id, file_id, exc_info=True,
        )

    # Update JSONB
    updated = dict(existing)
    if remaining:
        updated[task_key] = remaining
    else:
        updated.pop(task_key, None)

    test.task_attachments = updated if updated else None
    await _safe_commit(db)


@router.delete(
    "/{agent_id}/ab-tests/{test_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an A/B test",
)
async def delete_ab_test(
    agent_id: str,
    test_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(ab_test_delete_rate_limit),
) -> None:
    await get_single_step_agent(agent_id, current_user.id, db)
    test = await _get_user_test(db, test_id, current_user.id)

    if test.status == ABTestStatus.RUNNING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "TEST_RUNNING", "message": "Cancel the test before deleting it"},
        )

    # Clean up uploaded files
    if test.task_attachments:
        await asyncio.to_thread(delete_ab_test_files, current_user.id, test_id)

    await db.delete(test)
    await _safe_commit(db)


# ── Helpers ──────────────────────────────────────────────────


async def _get_user_test(db: AsyncSession, test_id: str, user_id: str) -> ABTest:
    result = await db.execute(
        select(ABTest).where(
            ABTest.id == test_id,
            ABTest.user_id == user_id,
        )
    )
    test = result.scalar_one_or_none()
    if not test:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TEST_NOT_FOUND", "message": "A/B test not found"},
        )
    return test


# ── WebSocket ─────────────────────────────────────────────────

AB_TEST_WS_TIMEOUT_MIN = 600  # 10 minutes minimum
AB_TEST_WS_TIMEOUT_PER_RUN = 150  # 2.5 minutes per run (engine timeout is 120s + overhead)
AB_TEST_WS_TIMEOUT_MAX = 7200  # 2 hours hard cap


@router.websocket("/{agent_id}/ab-tests/{test_id}/ws")
async def ab_test_ws(
    agent_id: str,
    test_id: str,
    websocket: WebSocket,
    token: str = Query(...),
) -> None:
    """WebSocket for realtime A/B test progress updates."""
    from app.api.v1.runs import _ws_authenticate, _ws_subscribe_and_forward

    user_id = await _ws_authenticate(websocket, token)
    if not user_id:
        return

    async with AsyncSessionFactory() as db:
        # Verify user is active
        user_result = await db.execute(
            select(User.is_active).where(User.id == user_id)
        )
        is_active = user_result.scalar_one_or_none()
        if not is_active:
            await websocket.close(code=4401)
            return

        # Verify test ownership
        result = await db.execute(
            select(ABTest).where(
                ABTest.id == test_id,
                ABTest.user_id == user_id,
                ABTest.agent_id == agent_id,
            )
        )
        test = result.scalar_one_or_none()
        if not test:
            await websocket.close(code=4404)
            return

        # If test already finished, send done immediately
        if test.status in ABTestStatus.TERMINAL:
            msg = json.dumps({
                "event": "done",
                "data": {"status": test.status, "result": test.error_message or ""},
            })
            await websocket.send_text(msg)
            await websocket.close()
            return

        # Compute a dynamic timeout based on total runs so the WebSocket
        # stays open long enough for large tests (each run can take up to
        # ENGINE_TIMEOUT=120s).
        ws_timeout = min(
            max(AB_TEST_WS_TIMEOUT_MIN, test.total_runs * AB_TEST_WS_TIMEOUT_PER_RUN),
            AB_TEST_WS_TIMEOUT_MAX,
        )

    await _ws_subscribe_and_forward(websocket, f"ab_test:{test_id}", ws_timeout)
