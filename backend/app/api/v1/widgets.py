import asyncio
import functools
import json
import logging
import secrets as stdlib_secrets
import zlib
from pathlib import Path
from datetime import datetime, timezone
from secrets import token_hex
from urllib.parse import urlparse

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, status
from fastapi.responses import HTMLResponse
from sqlalchemy import and_, select, update, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent
from app.core.database import AsyncSessionFactory, get_db
from app.core.engine import TIMEOUT_SECONDS
from app.core.llm_router import get_credit_cost, select_model, get_provider, get_concurrent_limit
from app.core.logging_config import request_id_var
from app.core.metrics import ws_active_connections
from app.core.rate_limit import check_rate_limit
from app.core.redis_client import get_pubsub_redis
from app.models.agent import Agent
from app.models.agent_widget import AgentWidget
from app.models.run import Run, RunStatus
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.schemas.run import RunOut
from app.schemas.widget import WidgetCreate, WidgetUpdate, WidgetOut, WidgetChatRequest
from app.schemas.responses import WidgetResponse, WidgetPublicConfigResponse, RunResponse
from app.workers.tasks import run_agent_task

logger = logging.getLogger(__name__)

management_router = APIRouter()
public_router = APIRouter()


async def _find_widget(agent_id: str, user_id: str, db: AsyncSession) -> AgentWidget | None:
    result = await db.execute(
        select(AgentWidget).where(
            and_(AgentWidget.agent_id == agent_id, AgentWidget.user_id == user_id)
        )
    )
    return result.scalar_one_or_none()


async def _get_owned_widget(agent_id: str, user_id: str, db: AsyncSession) -> AgentWidget:
    widget = await _find_widget(agent_id, user_id, db)
    if not widget:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WIDGET_NOT_FOUND", "message": "Widget not configured for this agent"},
        )
    return widget


# ── Management endpoints (authenticated) ─────────────────────


@management_router.get("/{agent_id}/widget", summary="Get widget config", response_model=WidgetResponse)
async def get_widget(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db, user=current_user)
    widget = await _find_widget(agent_id, current_user.id, db)

    if not widget:
        return {"status": "success", "data": None}

    return {
        "status": "success",
        "data": WidgetOut.model_validate(widget).model_dump(),
    }


@management_router.post("/{agent_id}/widget", status_code=status.HTTP_201_CREATED, summary="Create or update widget", response_model=WidgetResponse)
async def create_or_update_widget(
    agent_id: str,
    body: WidgetCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db, user=current_user)

    # Embeddable widgets are a Pro+ feature (matches the frontend gate).
    if current_user.tier == "free":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "UPGRADE_REQUIRED", "message": "Embeddable widgets require a Pro or Business plan."},
        )

    widget = await _find_widget(agent_id, current_user.id, db)

    if widget:
        widget.allowed_domains = body.allowed_domains
        widget.config = body.config.model_dump()
    else:
        widget = AgentWidget(
            agent_id=agent_id,
            user_id=current_user.id,
            widget_key=stdlib_secrets.token_urlsafe(32),
            allowed_domains=body.allowed_domains,
            config=body.config.model_dump(),
        )
        db.add(widget)

    await db.commit()
    await db.refresh(widget)
    logger.info("widget_upserted user=%s agent=%s", current_user.id, agent_id)

    return {
        "status": "success",
        "data": WidgetOut.model_validate(widget).model_dump(),
    }


@management_router.patch("/{agent_id}/widget", summary="Update widget settings", response_model=WidgetResponse)
async def update_widget(
    agent_id: str,
    body: WidgetUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db, user=current_user)
    widget = await _get_owned_widget(agent_id, current_user.id, db)

    if body.allowed_domains is not None:
        widget.allowed_domains = body.allowed_domains
    if body.config is not None:
        widget.config = body.config.model_dump()
    if body.is_active is not None:
        widget.is_active = body.is_active

    await db.commit()
    await db.refresh(widget)

    return {
        "status": "success",
        "data": WidgetOut.model_validate(widget).model_dump(),
    }


@management_router.delete("/{agent_id}/widget", status_code=status.HTTP_204_NO_CONTENT, summary="Delete widget")
async def delete_widget(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await get_owned_agent(agent_id, current_user.id, db, user=current_user)
    widget = await _get_owned_widget(agent_id, current_user.id, db)

    await db.delete(widget)
    await db.commit()
    logger.info("widget_deleted user=%s agent=%s", current_user.id, agent_id)


@management_router.post("/{agent_id}/widget/regenerate-key", summary="Regenerate widget key", response_model=WidgetResponse)
async def regenerate_widget_key(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db, user=current_user)
    widget = await _get_owned_widget(agent_id, current_user.id, db)

    widget.widget_key = stdlib_secrets.token_urlsafe(32)
    await db.commit()
    await db.refresh(widget)
    logger.info("widget_key_regenerated user=%s agent=%s", current_user.id, agent_id)

    return {
        "status": "success",
        "data": WidgetOut.model_validate(widget).model_dump(),
    }


# ── Public endpoints (no auth, rate-limited by IP) ───────────


@public_router.get("/{widget_key}/config", summary="Get widget public config", response_model=WidgetPublicConfigResponse)
async def get_widget_public_config(
    widget_key: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(AgentWidget, Agent.name).join(Agent, Agent.id == AgentWidget.agent_id).where(
            and_(
                AgentWidget.widget_key == widget_key,
                AgentWidget.is_active.is_(True),
                Agent.is_active.is_(True),
            )
        )
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WIDGET_NOT_FOUND", "message": "Widget not found or inactive"},
        )

    widget, agent_name = row
    return {
        "status": "success",
        "data": {"agent_name": agent_name, "config": widget.config},
    }


@public_router.post("/{widget_key}/chat", status_code=status.HTTP_201_CREATED, summary="Send message via widget", response_model=RunResponse)
async def widget_chat(
    widget_key: str,
    body: WidgetChatRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    client_ip = request.client.host if request.client else "unknown"
    await check_rate_limit(f"rl:widget:{widget_key}:{client_ip}", limit=10, window_seconds=60)

    # Single JOIN: widget + agent + user
    result = await db.execute(
        select(AgentWidget, Agent, User)
        .join(Agent, and_(Agent.id == AgentWidget.agent_id, Agent.is_active.is_(True)))
        .join(User, and_(User.id == AgentWidget.user_id, User.is_active.is_(True)))
        .where(
            AgentWidget.widget_key == widget_key,
            AgentWidget.is_active.is_(True),
        )
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WIDGET_NOT_FOUND", "message": "Widget not found, inactive, or agent/owner unavailable"},
        )

    widget, agent, user = row

    # SEC-H13: per-widget-owner global cap on top of the per-IP limit above.
    # Without this, a botnet can spread requests across IPs to drain the
    # owner's credits at 10/min × N_IPs — the per-IP limit doesn't protect
    # the budget. Limit is per-minute aggregate across all IPs hitting any
    # widget owned by this user.
    await check_rate_limit(f"rl:widget_owner:{user.id}", limit=120, window_seconds=60)

    # Domain validation
    origin = request.headers.get("origin", "")
    if widget.allowed_domains:
        origin_host = urlparse(origin).hostname or ""
        if not any(origin_host == d or origin_host.endswith(f".{d}") for d in widget.allowed_domains):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "DOMAIN_NOT_ALLOWED", "message": "This domain is not authorized"},
            )

    # BYOK + credit check
    model = select_model(user.tier, agent.model_preference, body.message)

    byok_result = await db.execute(
        select(UserApiKey.id).where(
            UserApiKey.user_id == user.id,
            UserApiKey.provider == get_provider(model),
            UserApiKey.is_active.is_(True),
        ).limit(1)
    )
    has_byok = byok_result.scalar_one_or_none() is not None

    if not has_byok:
        credit_cost = get_credit_cost(model)
        if user.credits < credit_cost:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={"code": "INSUFFICIENT_CREDITS", "message": "Agent owner has insufficient credits"},
            )

    # Concurrent limit check with deterministic advisory lock
    lock_id = zlib.crc32(str(widget.user_id).encode()) % (2**31)
    await db.execute(sa.text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": lock_id})

    concurrent_limit = get_concurrent_limit(user.tier)
    active_count = await db.execute(
        select(func.count()).select_from(Run).where(
            and_(Run.user_id == user.id, Run.status.in_(RunStatus.COUNTED))
        )
    )
    if active_count.scalar() >= concurrent_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "CONCURRENT_LIMIT_EXCEEDED", "message": "Too many concurrent runs"},
        )

    # Create run
    run = Run(
        agent_id=widget.agent_id,
        user_id=widget.user_id,
        task=body.message,
        status=RunStatus.PENDING,
        origin="widget",
    )
    db.add(run)

    await db.execute(
        update(AgentWidget)
        .where(AgentWidget.id == widget.id)
        .values(
            last_conversation_at=datetime.now(timezone.utc),
            total_conversations=AgentWidget.total_conversations + 1,
        )
    )

    await db.commit()
    await db.refresh(run)

    await asyncio.to_thread(run_agent_task.delay, run.id)
    logger.info("widget_chat widget=%s agent=%s run=%s ip=%s", widget_key, widget.agent_id, run.id, client_ip)

    data = RunOut.model_validate(run).model_dump()
    data["agent_name"] = agent.name
    return {"status": "success", "data": data}


_DONE_STATUSES = RunStatus.TERMINAL


@public_router.websocket("/{widget_key}/ws/{run_id}")
async def widget_run_ws(
    widget_key: str,
    run_id: str,
    websocket: WebSocket,
) -> None:
    """WebSocket for widget run streaming — authenticates via widget_key, no JWT required."""
    request_id_var.set(f"ws-widget-{token_hex(6)}")

    async with AsyncSessionFactory() as db:
        # Single JOIN: verify widget is active and run belongs to widget owner
        result = await db.execute(
            select(Run)
            .join(AgentWidget, and_(
                AgentWidget.user_id == Run.user_id,
                AgentWidget.widget_key == widget_key,
                AgentWidget.is_active.is_(True),
            ))
            .where(Run.id == run_id)
        )
        run = result.scalar_one_or_none()
        if not run:
            await websocket.close(code=4404)
            return

        await websocket.accept()

        if run.status in _DONE_STATUSES:
            msg = json.dumps({
                "event": "done",
                "data": {"status": run.status, "result": run.result or run.error_message or ""},
            })
            await websocket.send_text(msg)
            await websocket.close()
            return

    # Subscribe to Redis Pub/Sub for live streaming
    ws_active_connections.inc()
    try:
        redis = await get_pubsub_redis()
        channel = f"run:{run_id}"
        timeout = TIMEOUT_SECONDS + 30

        async with redis.pubsub() as ps:
            await ps.subscribe(channel)
            end = asyncio.get_event_loop().time() + timeout
            async for message in ps.listen():
                if asyncio.get_event_loop().time() > end:
                    break
                if message["type"] != "message":
                    continue
                data_str = message["data"]
                if isinstance(data_str, bytes):
                    data_str = data_str.decode()
                try:
                    await websocket.send_text(data_str)
                except Exception:
                    break
                try:
                    event_payload = json.loads(data_str)
                    if event_payload.get("event") == "done":
                        break
                except (json.JSONDecodeError, KeyError):
                    pass
            await ps.unsubscribe(channel)
    except Exception:
        logger.debug("widget_ws error widget=%s run=%s", widget_key, run_id, exc_info=True)
    finally:
        ws_active_connections.dec()
        try:
            await websocket.close()
        except Exception:
            pass


_STATIC_DIR = Path(__file__).resolve().parent.parent.parent / "static"


@functools.lru_cache(maxsize=4)
def _load_static_cached(filename: str) -> str:
    return (_STATIC_DIR / filename).read_text()


def _load_static(filename: str) -> str:
    """Read static file. Cached in production, fresh in development."""
    from app.config import get_settings
    if get_settings().APP_ENV == "production":
        return _load_static_cached(filename)
    return (_STATIC_DIR / filename).read_text()


@public_router.get("/embed.js", summary="Serve widget embed script")
async def widget_embed_js() -> HTMLResponse:
    return HTMLResponse(_load_static("widget-embed.js"), media_type="application/javascript")


@public_router.get("/embed/{widget_key}", summary="Serve widget embed page", response_class=HTMLResponse)
async def widget_embed_page(widget_key: str) -> HTMLResponse:
    return HTMLResponse(_load_static("widget-embed.html"))
