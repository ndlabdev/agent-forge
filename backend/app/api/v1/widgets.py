import functools
import logging
import secrets as stdlib_secrets
from datetime import datetime, timezone
from pathlib import Path
from secrets import token_hex
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, WebSocket, status
from fastapi.responses import HTMLResponse
from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent
from app.core import widgets
from app.core.agent_access import Access, can_run_unattended, plan_of
from app.core.database import AsyncSessionFactory, get_db
from app.core.engine import MAX_EXTRA_TIMEOUT_SECONDS, TIMEOUT_SECONDS
from app.core.llm_router import get_concurrent_limit
from app.core.logging_config import request_id_var
from app.core.rate_limit import _get_client_ip, check_rate_limit
from app.models.agent import Agent
from app.models.agent_widget import AgentWidget
from app.models.run import RunStatus
from app.models.user import User
from app.schemas.pipeline import has_approval_step
from app.schemas.widget import WidgetChatRequest, WidgetCreate, WidgetOut, WidgetRateRequest, WidgetUpdate
from app.schemas.responses import WidgetResponse, WidgetPublicConfigResponse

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
    out = WidgetOut.model_validate(widget).model_dump()
    out.update(await widgets.stats(db, widget))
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



async def _note(db: AsyncSession, agent: Any, widget: AgentWidget, user_id: str, event: str, summary: str,
                **meta: Any) -> None:
    """A change to a website widget, on the Activity page of its agent's space (never its key)."""
    from app.utils.activity import record_activity
    await record_activity(db, org_id=agent.org_id, actor_id=user_id, event_type=event, target_type="widget",
                          target_id=widget.id, target_name=agent.name, agent_id=agent.id, summary=summary,
                          metadata={"agent": agent.name, **meta})


def _widget_changes(widget: AgentWidget, values: dict[str, Any]) -> list[str]:
    return sorted(f for f, v in values.items() if v is not None and getattr(widget, f) != v)

@management_router.get("/{agent_id}/widget", summary="Get widget config", response_model=WidgetResponse)
async def get_widget(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db, user=current_user, need=Access.AUTOMATE)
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
    agent = await get_owned_agent(agent_id, current_user.id, db, user=current_user, need=Access.AUTOMATE)
    await _require_paid(db, agent, current_user)
    visitor_tools = _check_visitor_tools(agent, body.visitor_tools)

    widget = await _find_widget(agent_id, current_user.id, db)
    if widget:
        changed = _widget_changes(widget, {
            "allowed_domains": body.allowed_domains, "config": body.config.model_dump(),
            "visitor_tools": visitor_tools, "daily_limit": body.daily_limit})
        widget.allowed_domains = body.allowed_domains
        widget.config = body.config.model_dump()
    else:
        changed = None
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
    await db.flush()
    if changed is None:
        await _note(db, agent, widget, current_user.id, "widget.created", f"made a website widget for {agent.name}")
    elif changed:
        await _note(db, agent, widget, current_user.id, "widget.updated", f"edited the website widget of {agent.name}",
                    changed=changed)

    await db.commit()
    await db.refresh(widget)
    await widgets.forget_public_view(widget.widget_key)
    logger.info("widget_upserted user=%s agent=%s", current_user.id, agent_id)
    return {"status": "success", "data": await _widget_out(db, widget, agent)}


@management_router.patch("/{agent_id}/widget", summary="Update widget settings", response_model=WidgetResponse)
async def update_widget(
    agent_id: str,
    body: WidgetUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db, user=current_user, need=Access.AUTOMATE)
    widget = await _get_owned_widget(agent_id, current_user.id, db)
    was_active = widget.is_active
    changed = _widget_changes(widget, {
        "allowed_domains": body.allowed_domains, "config": body.config.model_dump() if body.config else None,
        "visitor_tools": body.visitor_tools, "daily_limit": body.daily_limit})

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
    if was_active != widget.is_active:
        await _note(db, agent, widget, current_user.id, "widget.enabled" if widget.is_active else "widget.disabled",
                    f"turned {'on' if widget.is_active else 'off'} the website widget of {agent.name}")
    if changed:
        await _note(db, agent, widget, current_user.id, "widget.updated", f"edited the website widget of {agent.name}",
                    changed=changed)

    await db.commit()
    await db.refresh(widget)
    await widgets.forget_public_view(widget.widget_key)
    return {"status": "success", "data": await _widget_out(db, widget, agent)}


@management_router.delete("/{agent_id}/widget", status_code=status.HTTP_204_NO_CONTENT, summary="Delete widget")
async def delete_widget(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    agent = await get_owned_agent(agent_id, current_user.id, db, user=current_user, need=Access.AUTOMATE)
    widget = await _get_owned_widget(agent_id, current_user.id, db)

    key = widget.widget_key
    await _note(db, agent, widget, current_user.id, "widget.deleted", f"deleted the website widget of {agent.name}")
    await db.delete(widget)
    await db.commit()
    await widgets.forget_public_view(key)
    logger.info("widget_deleted user=%s agent=%s", current_user.id, agent_id)


@management_router.post("/{agent_id}/widget/regenerate-key", summary="Regenerate widget key", response_model=WidgetResponse)
async def regenerate_widget_key(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db, user=current_user, need=Access.AUTOMATE)
    widget = await _get_owned_widget(agent_id, current_user.id, db)

    old_key = widget.widget_key
    widget.widget_key = stdlib_secrets.token_urlsafe(32)
    await _note(db, agent, widget, current_user.id, "widget.rotated", f"made a new key for the website widget of {agent.name}")
    await db.commit()
    await db.refresh(widget)
    await widgets.forget_public_view(old_key)
    logger.info("widget_key_regenerated user=%s agent=%s", current_user.id, agent_id)
    return {"status": "success", "data": await _widget_out(db, widget, agent)}


@management_router.get("/{agent_id}/widget/conversations", summary="Visitors' conversations")
async def list_widget_conversations(
    agent_id: str,
    before: datetime | None = Query(None, description="last_message_at of the last one shown"),
    limit: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The conversations visitors had with this agent's widget, latest first.
    Each one is read (and deleted) like any chat: /chat/sessions/{id}."""
    await get_owned_agent(agent_id, current_user.id, db, user=current_user, need=Access.AUTOMATE)
    from app.models.chat import ChatSession
    stmt = (select(ChatSession.id, ChatSession.title, ChatSession.message_count,
                   ChatSession.last_message_at, ChatSession.created_at)
            .where(ChatSession.user_id == current_user.id, ChatSession.agent_id == agent_id,
                   ChatSession.origin == widgets.WIDGET_ORIGIN, ChatSession.last_message_at.is_not(None))
            .order_by(ChatSession.last_message_at.desc()).limit(limit + 1))
    if before is not None:
        stmt = stmt.where(ChatSession.last_message_at < before)
    rows = (await db.execute(stmt)).all()
    more = len(rows) > limit
    rows = rows[:limit]
    return {"status": "success", "data": [r._asdict() for r in rows],
            "next_before": rows[-1].last_message_at.isoformat() if more and rows else None}


# ── Public endpoints (no auth, rate-limited by IP) ───────────


@public_router.get("/{widget_key}/config", summary="Get widget public config", response_model=WidgetPublicConfigResponse)
async def get_widget_public_config(
    widget_key: str,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Asked on every page view of the owner's site: from Redis (core/widgets.public_view)."""
    await check_rate_limit(f"rl:widget_cfg:{_get_client_ip(request)}", limit=120, window_seconds=60)
    view = await widgets.public_view(db, widget_key)
    if not view:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WIDGET_NOT_FOUND", "message": "Widget not found or inactive"},
        )
    response.headers["Cache-Control"] = "public, max-age=60"
    from app.config import get_settings
    return {"status": "success", "data": {"agent_name": view["agent_name"], "config": view["config"],
                                          "site_url": get_settings().FRONTEND_URL}}


VISITOR_HEADER = "X-Widget-Visitor"
VISITOR_PROTOCOL = "visitor."  # the stream's token rides in Sec-WebSocket-Protocol


def _visitor_of(request: Request) -> str:
    """The SHA-256 of the visitor's token (made and kept by their browser)."""
    hashed = widgets.token_hash(request.headers.get(VISITOR_HEADER))
    if hashed is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {
            "code": "VISITOR_REQUIRED", "message": "Reload the page and try again"})
    return hashed


@public_router.post("/{widget_key}/chat", status_code=status.HTTP_201_CREATED, summary="Send message via widget")
async def widget_chat(
    widget_key: str,
    body: WidgetChatRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A visitor's message: a turn of their conversation, an ordinary run of
    the widget owner's, with every guard of core/widgets.py — only from the
    embed page, the owner's plan and access, a share of their runs at once,
    a daily cap for the widget and one for the visitor."""
    client_ip = _get_client_ip(request)
    await check_rate_limit(f"rl:widget:{widget_key}:{client_ip}", limit=10, window_seconds=60)
    if not widgets.from_embed_page(request.headers.get("origin"), request.headers.get("host")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "NOT_FROM_WIDGET", "message": "Messages are sent from the widget on its website"})
    hashed = _visitor_of(request)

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
    if not await can_run_unattended(db, owner.id, agent):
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
    # of runs at once, both daily counts, the conversation, the message and its
    # run — a refused run rolls them all back, and messages at once can't
    # overshoot the share.
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(owner.id))))
    if await widgets.widget_runs_full(db, owner.id, get_concurrent_limit(plan)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, {
            "code": "WIDGET_BUSY", "message": "Busy right now — try again in a moment"})
    counted, today = await widgets.count_message(db, widget)
    if not counted:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, {
            "code": "WIDGET_DAILY_LIMIT", "message": "This chat has answered all it can today — try again tomorrow"})
    visitor = await widgets.count_visitor(db, widget.id, hashed)
    if visitor is None:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, {
            "code": "VISITOR_DAILY_LIMIT", "message": "You've sent a lot of messages today — please come back tomorrow"})
    session, new = await widgets.conversation_for(db, visitor, agent.id, owner.id)
    try:
        from app.api.v1.chat import _send_message_core
        sent = await _send_message_core(session.id, body.message, None, owner, db, origin=widgets.WIDGET_ORIGIN)
    except HTTPException:
        await db.rollback()
        # What the owner would read (credits, plan, model) is not the visitor's business.
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, {
            "code": "WIDGET_UNAVAILABLE", "message": "This chat isn't available right now — try again later"})

    await widgets.notify_usage(db, widget, agent.name, today)
    stats = {"last_conversation_at": datetime.now(timezone.utc)}
    if new:
        stats["total_conversations"] = AgentWidget.total_conversations + 1
    await db.execute(update(AgentWidget).where(AgentWidget.id == widget.id).values(**stats))
    await db.commit()
    run_id = sent["data"]["run_id"]
    logger.info("widget_chat widget=%s agent=%s run=%s new_conversation=%s", widget.id, widget.agent_id, run_id, new)
    return {"status": "success", "data": {"run_id": run_id}}


@public_router.post("/{widget_key}/rate", summary="The visitor rates an answer")
async def widget_rate(
    widget_key: str,
    body: WidgetRateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Thumbs up / down on an answer of the visitor's own conversation. The
    owner sees it; Auto-Optimize doesn't use it (only the owner's ratings)."""
    await check_rate_limit(f"rl:widget_rate:{_get_client_ip(request)}", limit=30, window_seconds=60)
    if not widgets.from_embed_page(request.headers.get("origin"), request.headers.get("host")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "NOT_FROM_WIDGET", "message": "Ratings are sent from the widget on its website"})
    outcome = await widgets.rate(db, widget_key, _visitor_of(request), body.run_id, body.rating)
    if outcome == "not_found":
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "ANSWER_NOT_FOUND", "message": "Answer not found"})
    if outcome == "not_done":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "ANSWER_NOT_DONE", "message": "Not answered yet"})
    await db.commit()
    return {"status": "success", "data": {"run_id": body.run_id, "rating": body.rating or None}}


@public_router.get("/{widget_key}/conversation", summary="The visitor's conversation, to show again")
async def widget_conversation(
    widget_key: str,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """What the visitor holding this token said and was answered, so a reload
    shows it again. Only theirs: the token is the key (a same-origin GET
    carries no Origin; no CORS, so other sites can't read it)."""
    await check_rate_limit(f"rl:widget_conv:{_get_client_ip(request)}", limit=60, window_seconds=60)
    hashed = _visitor_of(request)
    response.headers["Cache-Control"] = "no-store"
    return {"status": "success", "data": {"messages": await widgets.visitor_conversation(db, widget_key, hashed)}}


@public_router.websocket("/{widget_key}/ws/{run_id}")
async def widget_run_ws(
    widget_key: str,
    run_id: str,
    websocket: WebSocket,
) -> None:
    """A visitor's run, live: only from the embed page, only a run of the
    conversation of the visitor whose token it carries, and only the answer's
    text and how it ended
    (core/widgets.visitor_event). Bounded by the run's own time limit."""
    request_id_var.set(f"ws-widget-{token_hex(6)}")
    if not widgets.from_embed_page(websocket.headers.get("origin"), websocket.headers.get("host")):
        await websocket.close(code=4403)
        return
    try:  # each stream holds a Redis subscription
        await check_rate_limit(f"rl:widget_ws:{_get_client_ip(websocket)}", limit=30, window_seconds=60)
    except HTTPException:
        await websocket.close(code=4429)
        return
    protocol = next((p.strip() for p in websocket.headers.get("sec-websocket-protocol", "").split(",")
                     if p.strip().startswith(VISITOR_PROTOCOL)), "")
    hashed = widgets.token_hash(protocol[len(VISITOR_PROTOCOL):])
    run = None
    if hashed:
        async with AsyncSessionFactory() as db:
            run = await widgets.run_for_stream(db, widget_key, run_id, hashed)
    if not run:
        await websocket.close(code=4404)
        return
    await websocket.accept(subprotocol=protocol)
    if run.status in RunStatus.TERMINAL:
        await websocket.send_text(widgets.visitor_done(run.status, run.result))
        await websocket.close()
        return
    # Subscribes, then replays what was sent before (a run that ended in
    # between is in the log): nothing is missed, and the wait is bounded.
    from app.api.v1.runs import _ws_subscribe_and_forward
    # Bounded by the longest a run may take (multi-step agents, deep research
    # and the browser run past TIMEOUT_SECONDS); a normal run ends long before.
    await _ws_subscribe_and_forward(websocket, f"run:{run_id}",
                                    TIMEOUT_SECONDS + MAX_EXTRA_TIMEOUT_SECONDS + 30,
                                    transform=widgets.visitor_event)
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
async def widget_embed_page(widget_key: str, request: Request, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """The chat page the widget shows in its iframe — framed only by the
    widget's domains (CSP frame-ancestors; any site when none are set)."""
    await check_rate_limit(f"rl:widget_cfg:{_get_client_ip(request)}", limit=120, window_seconds=60)
    view = await widgets.public_view(db, widget_key)
    policy = widgets.frame_ancestors(view["domains"]) if view else "frame-ancestors 'none'"
    return HTMLResponse(_load_static("widget-embed.html"), headers={
        "Content-Security-Policy": policy, "Cache-Control": "private, max-age=60"})
