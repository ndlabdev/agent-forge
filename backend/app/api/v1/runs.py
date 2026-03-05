import asyncio
import json
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select, and_, or_

from app.api.deps import get_current_user
from app.core.database import AsyncSessionFactory, get_db
from app.core.engine import TIMEOUT_SECONDS
from app.config import get_settings
from app.core.rate_limit import check_rate_limit, run_rate_limit
from app.core.redis_client import get_redis
from app.models.agent import Agent
from app.models.run import Run
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.schemas.responses import RunListResponse, RunResponse
from app.schemas.run import RunCreate, RunOut
from app.utils.pagination import encode_cursor, decode_cursor
from app.utils.security import decode_token
from app.workers.tasks import run_agent_task

logger = logging.getLogger(__name__)

agents_router = APIRouter()
runs_router = APIRouter()


def _run_response(run: Run, agent_name: str | None = None) -> dict:
    data = RunOut.model_validate(run).model_dump()
    data["agent_name"] = agent_name
    return {"status": "success", "data": data}


@agents_router.post("/{agent_id}/run", status_code=status.HTTP_201_CREATED, summary="Start a new agent run", response_model=RunResponse)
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

    from app.core.llm_router import select_model, get_credit_cost, get_concurrent_limit, get_provider
    model = select_model(current_user.tier, agent.model_preference, body.task)
    credit_cost = get_credit_cost(model)

    # Check if user has an active BYOK key for the model's provider
    byok_result = await db.execute(
        select(UserApiKey.id).where(
            UserApiKey.user_id == current_user.id,
            UserApiKey.provider == get_provider(model),
            UserApiKey.is_active == True,  # noqa: E712
        ).limit(1)
    )
    has_byok = byok_result.scalar_one_or_none() is not None

    # Fast-fail credit check — the real atomic deduction happens in tasks.py
    if not has_byok and current_user.credits < credit_cost:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={"code": "INSUFFICIENT_CREDITS", "message": f"Need {credit_cost} credits for this run ({model})"},
        )

    concurrent_limit = get_concurrent_limit(current_user.tier)
    active_count_result = await db.execute(
        select(func.count()).select_from(Run).where(
            and_(Run.user_id == current_user.id, Run.status.in_(["pending", "running"]))
        )
    )
    if active_count_result.scalar() >= concurrent_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "CONCURRENT_LIMIT_EXCEEDED",
                "message": f"Maximum {concurrent_limit} concurrent runs allowed on {current_user.tier} plan",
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


@runs_router.get("", summary="List runs with cursor pagination", response_model=RunListResponse)
async def list_runs(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    agent_id: str | None = Query(default=None),
    run_status: str | None = Query(default=None, alias="status", description="Filter by status: pending, running, success, error, timeout"),
    model: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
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
    next_cursor = encode_cursor(items[-1][0].created_at, items[-1][0].id) if has_more else None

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
    current_user: User = Depends(get_current_user),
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


_VALID_RUN_STATUSES = {"pending", "running", "success", "error", "timeout"}
_DONE_STATUSES = {"success", "error", "timeout"}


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

    await websocket.accept()

    # Auth: decode JWT token from query param (must be access token)
    try:
        payload = decode_token(token)
    except HTTPException:
        await websocket.close(code=4401)
        return

    if payload.get("type") != "access":
        await websocket.close(code=4401)
        return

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
                        await websocket.send_text(message["data"])
                        try:
                            event_payload = json.loads(message["data"])
                        except json.JSONDecodeError:
                            logger.warning("Malformed JSON from Redis pubsub: %s", message["data"][:200])
                            continue
                        if event_payload.get("event") == "done":
                            break
                except WebSocketDisconnect:
                    pass
    except TimeoutError:
        await websocket.close(code=1001)
    except Exception:
        await websocket.close(code=1011)
