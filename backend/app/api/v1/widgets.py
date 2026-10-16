import asyncio
import functools
import json
import logging
import secrets as stdlib_secrets
from datetime import datetime, timezone
from pathlib import Path
from secrets import token_hex

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, status
from fastapi.responses import HTMLResponse
from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent
from app.core import widgets
from app.core.agent_access import can_use_agent, plan_of
from app.core.database import AsyncSessionFactory, get_db
from app.core.engine import TIMEOUT_SECONDS
from app.core.llm_router import get_concurrent_limit
from app.core.logging_config import request_id_var
from app.core.metrics import ws_active_connections
from app.core.rate_limit import _get_client_ip, check_rate_limit
from app.core.redis_client import get_pubsub_redis
from app.models.agent import Agent
from app.models.agent_widget import AgentWidget
from app.models.run import Run, RunStatus
from app.models.user import User
from app.schemas.pipeline import has_approval_step
from app.schemas.run import RunOut
from app.schemas.widget import WidgetCreate, WidgetUpdate, WidgetOut, WidgetChatRequest
from app.schemas.responses import WidgetResponse, WidgetPublicConfigResponse, RunResponse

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


async def _widget_out(db: AsyncSession, widget: AgentWidget, agent: Agent) -> dict:
    from app.models.agent_widget import WidgetUsage
    today = (await db.execute(select(WidgetUsage.messages).where(
        WidgetUsage.widget_id == widget.id, WidgetUsage.day == datetime.now(timezone.utc).date()))).scalar_one_or_none()
    out = WidgetOut.model_validate(widget).model_dump()
    out["messages_today"] = today or 0
    out["action_tools"] = widgets.action_tools_of(agent)
    return out


def _check_visitor_tools(agent: Agent, chosen: list[str]) -> list[str]:
    """Only the agent's own action tools can be opened to visitors."""
    allowed = set(widgets.action_tools_of(agent))
    unknown = [t for t in chosen if t not in allowed]
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {
            "code": "UNKNOWN_TOOLS", "message": f"Not an action tool of this agent: {', '.join(unknown)}"})
    return list(dict.fromkeys(chosen))


async def _require_paid(db: AsyncSession, agent: Agent, user: User) -> None:
    """Widgets follow the plan the agent's runs go by (its organization's)."""
    if await plan_of(db, agent, user) == "free":
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "UPGRADE_REQUIRED", "message": "Embeddable widgets require a Pro or Business plan."})


# ── Management endpoints (authenticated) ─────────────────────


@management_router.get("/{agent_id}/widget", summary="Get widget config", response_model=WidgetResponse)
async def get_widget(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db, user=current_user)
    widget = await _find_widget(agent_id, current_user.id, db)
    if not widget:
        return {"status": "success", "data": None}
    return {"status": "success", "data": await _widget_out(db, widget, agent)}


@management_router.post("/{agent_id}/widget", status_code=status.HTTP_201_CREATED, summary="Create or update widget", response_model=WidgetResponse)
async def create_or_update_widget(
    agent_id: str,
    body: WidgetCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db, user=current_user)
    await _require_paid(db, agent, current_user)
    visitor_tools = _check_visitor_tools(agent, body.visitor_tools)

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
    widget.visitor_tools = visitor_tools
    widget.daily_limit = body.daily_limit

    await db.commit()
    await db.refresh(widget)
    logger.info("widget_upserted user=%s agent=%s", current_user.id, agent_id)
    return {"status": "success", "data": await _widget_out(db, widget, agent)}


@management_router.patch("/{agent_id}/widget", summary="Update widget settings", response_model=WidgetResponse)
async def update_widget(
    agent_id: str,
    body: WidgetUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db, user=current_user)
    widget = await _get_owned_widget(agent_id, current_user.id, db)

    if body.allowed_domains is not None:
        widget.allowed_domains = body.allowed_domains
    if body.config is not None:
        widget.config = body.config.model_dump()
    if body.is_active is not None:
        if body.is_active:
            await _require_paid(db, agent, current_user)
        widget.is_active = body.is_active
    if body.visitor_tools is not None:
        widget.visitor_tools = _check_visitor_tools(agent, body.visitor_tools)
    if body.daily_limit is not None:
        widget.daily_limit = body.daily_limit

    await db.commit()
    await db.refresh(widget)
    return {"status": "success", "data": await _widget_out(db, widget, agent)}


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
    agent = await get_owned_agent(agent_id, current_user.id, db, user=current_user)
    widget = await _get_owned_widget(agent_id, current_user.id, db)

    widget.widget_key = stdlib_secrets.token_urlsafe(32)
    await db.commit()
    await db.refresh(widget)
    logger.info("widget_key_regenerated user=%s agent=%s", current_user.id, agent_id)
    return {"status": "success", "data": await _widget_out(db, widget, agent)}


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
    """A visitor's message: an ordinary run of the widget owner's, with every
    guard of core/widgets.py — only from the embed page, the owner's plan and
    access, a share of their runs at once, a daily cap."""
    client_ip = _get_client_ip(request)
    await check_rate_limit(f"rl:widget:{widget_key}:{client_ip}", limit=10, window_seconds=60)
    if not widgets.from_embed_page(request.headers.get("origin"), request.headers.get("host")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "NOT_FROM_WIDGET", "message": "Messages are sent from the widget on its website"})

    row = (await db.execute(
        select(AgentWidget, Agent, User)
        .join(Agent, and_(Agent.id == AgentWidget.agent_id, Agent.is_active.is_(True)))
        .join(User, and_(User.id == AgentWidget.user_id, User.is_active.is_(True)))
        .where(AgentWidget.widget_key == widget_key, AgentWidget.is_active.is_(True))
    )).one_or_none()
    not_found = HTTPException(status.HTTP_404_NOT_FOUND, {
        "code": "WIDGET_NOT_FOUND", "message": "Widget not found, inactive, or agent/owner unavailable"})
    if row is None:
        raise not_found
    widget, agent, owner = row
    if not await can_use_agent(db, owner.id, agent):
        raise not_found

    # SEC-H13: per-owner cap across all IPs, on top of the per-IP one.
    await check_rate_limit(f"rl:widget_owner:{owner.id}", limit=120, window_seconds=60)
    plan = await plan_of(db, agent, owner)
    if plan == "free":
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "PLAN_REQUIRED", "message": "This widget is not available right now"})
    if has_approval_step(agent.pipeline):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {
            "code": "NOT_FOR_VISITORS", "message": "This agent waits for approvals and can't answer visitors"})
    # One transaction, under the lock run creation takes on the owner: the share
    # of runs at once, the daily count and the run itself — a refused run
    # rolls the count back, and messages at once can't overshoot the share.
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(owner.id))))
    if await widgets.widget_runs_full(db, owner.id, get_concurrent_limit(plan)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, {
            "code": "WIDGET_BUSY", "message": "Busy right now — try again in a moment"})
    counted, today = await widgets.count_message(db, widget)
    if not counted:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, {
            "code": "WIDGET_DAILY_LIMIT", "message": "This chat has answered all it can today — try again tomorrow"})
    try:
        from app.api.v1.runs import _preflight_and_create_run
        run = await _preflight_and_create_run(agent.id, body.message, owner, db, agent=agent,
                                              origin=widgets.WIDGET_ORIGIN)
    except HTTPException as exc:
        await db.rollback()
        # What the owner would read (credits, plan, model) is not the visitor's business.
        raise HTTPException(exc.status_code, {
            "code": "WIDGET_UNAVAILABLE", "message": "This chat isn't available right now — try again later"})

    await widgets.notify_usage(db, widget, agent.name, today)
    await db.execute(update(AgentWidget).where(AgentWidget.id == widget.id).values(
        last_conversation_at=datetime.now(timezone.utc),
        total_conversations=AgentWidget.total_conversations + 1))
    await db.commit()
    logger.info("widget_chat widget=%s agent=%s run=%s", widget.id, widget.agent_id, run.id)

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
    # Only the embed page, and only a visitor's run of this widget's agent.
    if not widgets.from_embed_page(websocket.headers.get("origin"), websocket.headers.get("host")):
        await websocket.close(code=4403)
        return

    async with AsyncSessionFactory() as db:
        run = await widgets.run_for_stream(db, widget_key, run_id)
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
async def widget_embed_page(widget_key: str, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """The chat page the widget shows in its iframe — framed only by the
    widget's domains (CSP frame-ancestors; any site when none are set)."""
    domains = (await db.execute(select(AgentWidget.allowed_domains).where(
        AgentWidget.widget_key == widget_key, AgentWidget.is_active.is_(True)))).scalar_one_or_none()
    policy = widgets.frame_ancestors(domains) if domains is not None else "frame-ancestors 'none'"
    return HTMLResponse(_load_static("widget-embed.html"), headers={"Content-Security-Policy": policy})
