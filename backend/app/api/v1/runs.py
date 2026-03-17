import asyncio
import json
import logging
import uuid
from datetime import datetime

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select, and_, or_

from app.api.deps import get_current_user, get_owned_agent, require_scope
from app.core.rate_limit import check_rate_limit, run_rate_limit
from app.core.database import AsyncSessionFactory, get_db
from app.core.engine import TIMEOUT_SECONDS
from app.config import get_settings
from app.core.redis_client import get_redis
from app.models.agent import Agent
from app.models.run import Run, RunStatus
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.schemas.responses import RunListResponse, RunResponse
from app.schemas.run import RunCreate, RunOut
from app.utils.pagination import encode_cursor, decode_cursor
from app.utils.security import decode_token
from app.utils.activity import record_activity
from app.utils.storage import save_upload
from app.workers.tasks import run_agent_task

logger = logging.getLogger(__name__)

agents_router = APIRouter()
runs_router = APIRouter()

_VALID_RUN_STATUSES = RunStatus.ALL
_DONE_STATUSES = RunStatus.TERMINAL


def _run_response(run: Run, agent_name: str | None = None) -> dict:
    data = RunOut.model_validate(run).model_dump()
    data["agent_name"] = agent_name
    return {"status": "success", "data": data}


async def _preflight_and_create_run(
    agent_id: str,
    task: str,
    current_user: User,
    db: AsyncSession,
    attachments: list[dict] | None = None,
    run_id: str | None = None,
) -> Run:
    """Shared run creation logic: validates credits, concurrency, creates Run row."""
    agent = await get_owned_agent(agent_id, current_user.id, db)

    from app.core.llm_router import select_model, get_credit_cost, get_concurrent_limit, get_provider, get_models
    from app.models.organization import Organization

    db_models = await get_models(db)

    org = None
    if agent.org_id:
        org_result = await db.execute(
            select(Organization).where(and_(Organization.id == agent.org_id, Organization.is_active == True))  # noqa: E712
        )
        org = org_result.scalar_one_or_none()

    effective_tier = org.tier if org else current_user.tier
    model = select_model(effective_tier, agent.model_preference, task, db_models=db_models)
    credit_cost = get_credit_cost(model, db_models=db_models)

    byok_result = await db.execute(
        select(UserApiKey.id).where(
            UserApiKey.user_id == current_user.id,
            UserApiKey.provider == get_provider(model),
            UserApiKey.is_active == True,  # noqa: E712
        ).limit(1)
    )
    has_byok = byok_result.scalar_one_or_none() is not None

    if not has_byok:
        available_credits = org.credits if org else current_user.credits
        if available_credits < credit_cost:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={"code": "INSUFFICIENT_CREDITS", "message": f"Need {credit_cost} credits for this run ({model})"},
            )

    concurrent_limit = get_concurrent_limit(effective_tier)

    # Advisory lock on user ID prevents TOCTOU race where two concurrent
    # requests both pass the count check and both create runs.
    user_lock_key = func.hashtext(current_user.id)
    await db.execute(select(func.pg_advisory_xact_lock(user_lock_key)))

    active_count_result = await db.execute(
        select(func.count()).select_from(Run).where(
            and_(Run.user_id == current_user.id, Run.status.in_(RunStatus.ACTIVE))
        )
    )
    active_count = active_count_result.scalar() or 0
    if active_count >= concurrent_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "CONCURRENT_LIMIT_EXCEEDED",
                "message": f"Maximum {concurrent_limit} concurrent runs allowed on {effective_tier} plan",
            },
        )

    run_kwargs: dict = dict(
        agent_id=agent_id,
        user_id=current_user.id,
        task=task,
        status=RunStatus.PENDING,
        attachments=attachments,
    )
    if run_id:
        run_kwargs["id"] = run_id
    run = Run(**run_kwargs)
    db.add(run)
    await db.commit()
    await db.refresh(run)

    # Record org activity if agent belongs to an org
    if agent.org_id:
        await record_activity(
            db, org_id=agent.org_id, actor_id=current_user.id,
            event_type="run.started", target_type="run",
            target_id=run.id, target_name=agent.name,
            summary=f"started a run of {agent.name}",
        )
        await db.commit()

    run_agent_task.delay(run.id)
    return run


@agents_router.post("/{agent_id}/run", status_code=status.HTTP_201_CREATED, summary="Start a new agent run", response_model=RunResponse)
async def create_run(
    agent_id: str,
    body: RunCreate,
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rate_limit),
) -> dict:
    run = await _preflight_and_create_run(agent_id, body.task, current_user, db)
    return _run_response(run)


@agents_router.post("/{agent_id}/run/upload", status_code=status.HTTP_201_CREATED, summary="Start a run with file attachments", response_model=RunResponse)
async def create_run_with_files(
    agent_id: str,
    task: str = Form(..., min_length=1, max_length=10000),
    files: list[UploadFile] = File(...),
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rate_limit),
) -> dict:
    task = task.strip()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_TASK", "message": "Task cannot be empty or whitespace only"},
        )

    if not files:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "NO_FILES", "message": "At least one file is required"},
        )

    settings = get_settings()
    if len(files) > settings.UPLOAD_MAX_FILES_PER_RUN:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "TOO_MANY_FILES", "message": f"Maximum {settings.UPLOAD_MAX_FILES_PER_RUN} files per run"},
        )

    # Pre-generate run ID so files are stored under the actual run directory
    run_id = str(uuid.uuid4())

    attachment_list = []
    try:
        for file in files:
            att = await save_upload(current_user.id, run_id, file)
            attachment_list.append(att)
    except ValueError as exc:
        from app.utils.storage import delete_run_files
        await asyncio.to_thread(delete_run_files, current_user.id, run_id)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "UPLOAD_ERROR", "message": str(exc)},
        )

    try:
        run = await _preflight_and_create_run(
            agent_id, task, current_user, db,
            attachments=attachment_list, run_id=run_id,
        )
    except Exception:
        # Clean up orphaned files if run creation fails (e.g. insufficient credits)
        from app.utils.storage import delete_run_files
        await asyncio.to_thread(delete_run_files, current_user.id, run_id)
        raise

    return _run_response(run)


@runs_router.get("", summary="List runs with cursor pagination", response_model=RunListResponse)
async def list_runs(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    agent_id: str | None = Query(default=None),
    run_status: str | None = Query(default=None, alias="status", description="Filter by status: pending, running, success, error, timeout"),
    model: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    base_filter = Run.user_id == current_user.id

    # Shared filters (applied to both counts and main query)
    shared_filters = []
    if agent_id:
        shared_filters.append(Run.agent_id == agent_id)
    if model:
        shared_filters.append(Run.model_used == model)
    if date_from:
        try:
            shared_filters.append(Run.created_at >= datetime.fromisoformat(date_from))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_DATE", "message": "Invalid date_from format. Use ISO 8601."},
            )
    if date_to:
        try:
            shared_filters.append(Run.created_at <= datetime.fromisoformat(date_to))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_DATE", "message": "Invalid date_to format. Use ISO 8601."},
            )

    if run_status and run_status not in _VALID_RUN_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_STATUS", "message": f"Invalid status. Must be one of: {', '.join(sorted(_VALID_RUN_STATUSES))}"},
        )

    # Status counts query
    counts_query = (
        select(Run.status, func.count().label("count"))
        .where(base_filter)
        .group_by(Run.status)
    )
    for f in shared_filters:
        counts_query = counts_query.where(f)
    counts_result = await db.execute(counts_query)
    counts = {row.status: row.count for row in counts_result.all()}

    # Total count
    total_query = select(func.count()).select_from(Run).where(base_filter)
    for f in shared_filters:
        total_query = total_query.where(f)
    if run_status:
        total_query = total_query.where(Run.status == run_status)
    total = (await db.execute(total_query)).scalar() or 0

    # Main query
    query = (
        select(Run, Agent.name.label("agent_name"))
        .outerjoin(Agent, Run.agent_id == Agent.id)
        .where(base_filter)
        .order_by(Run.created_at.desc(), Run.id.desc())
        .limit(limit + 1)
    )

    for f in shared_filters:
        query = query.where(f)

    if run_status:
        query = query.where(Run.status == run_status)

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Run.created_at < cursor_ts,
                and_(Run.created_at == cursor_ts, Run.id < cursor_id),
            )
        )

    result = await db.execute(query)
    rows = result.all()

    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = encode_cursor(items[-1][0].created_at, items[-1][0].id) if has_more and items else None

    data = []
    for run, agent_name in items:
        d = RunOut.model_validate(run).model_dump()
        d["agent_name"] = agent_name
        data.append(d)

    return {
        "status": "success",
        "data": data,
        "meta": {
            "next_cursor": next_cursor,
            "total": total,
            "counts": counts,
        },
    }


@runs_router.get("/{run_id}", summary="Get run details by ID", response_model=RunResponse)
async def get_run(
    run_id: str,
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(Run, Agent.name.label("agent_name"))
        .outerjoin(Agent, Run.agent_id == Agent.id)
        .where(and_(Run.id == run_id, Run.user_id == current_user.id))
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_FOUND", "message": "Run not found"},
        )
    run, agent_name = row
    return _run_response(run, agent_name)


def _render_markdown(run: Run, agent_name: str | None) -> str:
    """Render a completed run as a Markdown report."""
    lines: list[str] = ["# Run Report\n"]

    lines.append(f"**Agent:** {agent_name or 'Unknown'}")
    lines.append(f"**Task:** {run.task}")
    lines.append(f"**Status:** {run.status}")
    if run.model_used:
        lines.append(f"**Model:** {run.model_used}")
    if run.created_at:
        lines.append(f"**Created:** {run.created_at.isoformat()}")
    if run.completed_at:
        lines.append(f"**Completed:** {run.completed_at.isoformat()}")
    if run.duration_ms:
        lines.append(f"**Duration:** {run.duration_ms}ms")

    metrics = []
    if run.total_tokens:
        metrics.append(f"**Tokens:** {run.total_tokens:,}")
    if run.total_cost:
        metrics.append(f"**Cost:** ${float(run.total_cost):.6f}")
    if run.credits_used:
        metrics.append(f"**Credits:** {run.credits_used}")
    if metrics:
        lines.append(" | ".join(metrics))

    steps = run.steps or []
    if steps:
        lines.append("\n---\n")
        lines.append(f"## Execution Steps ({len(steps)} steps)\n")

        for step in steps:
            step_num = step.get("step", "?")
            model = step.get("model", "")
            tokens = step.get("tokens", 0)
            latency = step.get("latency_ms")
            cost = step.get("cost")

            header_parts = [f"### Step {step_num}"]
            if model:
                header_parts.append(model)
            header_parts.append(f"{tokens} tokens")
            if latency:
                header_parts.append(f"{latency}ms")
            if cost:
                header_parts.append(f"${cost:.6f}")
            lines.append(" — ".join(header_parts) + "\n")

            input_tok = step.get("input_tokens")
            output_tok = step.get("output_tokens")
            if input_tok or output_tok:
                lines.append(f"**Metrics:** {input_tok or 0} in / {output_tok or 0} out\n")

            output = step.get("output", "")
            if output:
                lines.append("**Output:**")
                lines.append(f"{output}\n")

            for tc in step.get("tool_calls", []):
                tc_status = "Error" if tc.get("is_error") else "OK"
                lines.append(f"#### Tool: {tc.get('name', 'unknown')} — {tc_status}\n")
                tc_input = tc.get("input", {})
                if tc_input:
                    lines.append("**Input:**")
                    lines.append(f"```json\n{json.dumps(tc_input, indent=2, default=str)}\n```\n")
                tc_result = tc.get("result", "")
                if tc_result:
                    lines.append("**Result:**")
                    lines.append(f"```\n{tc_result}\n```\n")

    if run.result:
        lines.append("\n---\n")
        lines.append("## Result\n")
        lines.append(run.result)

    if run.error_message:
        lines.append("\n---\n")
        lines.append("## Error\n")
        lines.append(run.error_message)

    return "\n".join(lines) + "\n"


@runs_router.get("/{run_id}/export", summary="Export run as Markdown or JSON")
async def export_run(
    run_id: str,
    format: Literal["markdown", "json"] = Query(default="markdown"),
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    result = await db.execute(
        select(Run, Agent.name.label("agent_name"))
        .outerjoin(Agent, Run.agent_id == Agent.id)
        .where(and_(Run.id == run_id, Run.user_id == current_user.id))
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_FOUND", "message": "Run not found"},
        )
    run, agent_name = row

    if run.status in RunStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "RUN_NOT_COMPLETE", "message": "Cannot export a run that is still in progress"},
        )

    short_id = run_id[:8]

    if format == "json":
        data = RunOut.model_validate(run).model_dump(mode="json")
        data["agent_name"] = agent_name
        content = json.dumps(data, indent=2, default=str)
        return Response(
            content=content,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="run-{short_id}.json"'},
        )

    md = _render_markdown(run, agent_name)
    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="run-{short_id}.md"'},
    )


@runs_router.websocket("/{run_id}/ws")
async def run_ws(
    run_id: str,
    websocket: WebSocket,
    token: str = Query(...),
) -> None:
    # Validate WebSocket origin — reject missing/empty origin to prevent CSRF
    origin = websocket.headers.get("origin", "")
    allowed = get_settings().ALLOWED_ORIGINS
    if not origin or origin not in allowed:
        await websocket.close(code=4403)
        return

    # Auth: decode JWT token from query param BEFORE accepting connection
    try:
        payload = decode_token(token)
    except HTTPException:
        await websocket.close(code=4401)
        return

    if payload.get("type") != "access":
        await websocket.close(code=4401)
        return

    await websocket.accept()

    user_id: str = payload["sub"]

    # Rate limit: 20 WebSocket connections per minute per user
    try:
        await check_rate_limit(f"rl:ws:{user_id}", limit=20, window_seconds=60)
    except HTTPException:
        await websocket.close(code=4429)
        return

    # Use manual session — Depends(get_db) lifetime is unreliable for long-lived WebSockets
    async with AsyncSessionFactory() as db:
        # Verify user is active
        user_result = await db.execute(
            select(User.is_active).where(User.id == user_id)
        )
        is_active = user_result.scalar_one_or_none()
        if not is_active:
            await websocket.close(code=4401)
            return

        # Verify user owns this run
        result = await db.execute(
            select(Run).where(and_(Run.id == run_id, Run.user_id == user_id))
        )
        run = result.scalar_one_or_none()
        if not run:
            await websocket.close(code=4404)
            return

        # If run already completed, send done immediately and close
        if run.status in _DONE_STATUSES:
            msg = json.dumps({
                "event": "done",
                "data": {"status": run.status, "result": run.result or run.error_message or ""},
            })
            await websocket.send_text(msg)
            await websocket.close()
            return

    # Subscribe to Redis Pub/Sub and forward events to client (no DB needed)
    try:
        redis = await get_redis()
        async with asyncio.timeout(TIMEOUT_SECONDS + 30):
            async with redis.pubsub() as ps:
                await ps.subscribe(f"run:{run_id}")
                try:
                    async for message in ps.listen():
                        if message["type"] != "message":
                            continue
                        # Validate JSON before forwarding to client
                        try:
                            event_payload = json.loads(message["data"])
                        except json.JSONDecodeError:
                            logger.warning("Malformed JSON from Redis pubsub: %s", message["data"][:200])
                            continue
                        await websocket.send_text(message["data"])
                        if event_payload.get("event") == "done":
                            break
                except WebSocketDisconnect:
                    pass
    except TimeoutError:
        await websocket.close(code=1001)
    except Exception:
        await websocket.close(code=1011)
