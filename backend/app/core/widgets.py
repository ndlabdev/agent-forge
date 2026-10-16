"""What a website visitor may do through an agent's widget, and the guards
around it.

A visitor is a stranger: the widget's key is public (it is in the page's
source), so nothing here trusts the caller. The guards:

- tools: a visitor's run gets the read-only tools only (tools/dry_run
  READ_ONLY_TOOLS, without code_execute), plus the action tools the owner chose for the widget —
  removed, not dry-run (a stub would make the agent say it did what it didn't);
  never a tool that waits for an approval, never delegation;
- money: every message is an ordinary run of the owner's (plan, credits of
  the right pool), within a daily cap counted in the database, and widget runs
  hold at most half of the owner's runs-at-once, so the owner's own work,
  schedules and webhooks keep running;
- where: the embed page may be framed only by the widget's domains
  (frame-ancestors); the chat and its stream answer only the embed page itself.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from html import escape as html_escape
from urllib.parse import urlparse

from sqlalchemy import and_, case, func, select, update
from sqlalchemy import delete as sa_delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_widget import AgentWidget, WidgetUsage, WidgetVisitor
from app.models.chat import ChatMessage, ChatSession
from app.models.notification import Notification
from app.models.run import Run, RunStatus

logger = logging.getLogger(__name__)

WIDGET_ORIGIN = "widget"
DEFAULT_DAILY_LIMIT = 500
# Of the owner's runs at once, widget runs may hold this share.
RUNS_AT_ONCE_SHARE = 0.5
NOTIFY_AT = (80, 100)


# ── Tools ────────────────────────────────────────────────────


# Read-only, but runs code a stranger can steer: only if the owner allows it.
OWNER_ENABLES = frozenset({"code_execute"})


def read_only_tools() -> frozenset[str]:
    """The tools every visitor gets."""
    from app.tools.dry_run import READ_ONLY_TOOLS
    return READ_ONLY_TOOLS - OWNER_ENABLES


async def visitor_tool_allowlist(db: AsyncSession, run: Run, agent: Agent) -> frozenset[str]:
    """The tools a run made through a widget may use: the read-only ones, and
    — on the widget's own agent, in the visitor's own run — the action tools
    its owner allowed. Minus any tool the agent asks a person to approve (no
    one is there to approve a visitor's request)."""
    allowed = set(read_only_tools())
    if run.parent_run_id is None:
        chosen = (await db.execute(select(AgentWidget.visitor_tools).where(
            AgentWidget.agent_id == agent.id, AgentWidget.user_id == run.user_id))).scalar_one_or_none()
        allowed |= set(chosen or [])
    approval = agent.approval_config or {}
    if approval.get("enabled"):
        allowed -= set(approval.get("tools") or [])
    return frozenset(allowed)


def action_tools_of(agent: Agent) -> list[str]:
    """The agent's tools a visitor can't use unless the owner allows them."""
    safe = read_only_tools()
    return [t for t in (agent.tools or []) if t not in safe]


# ── Money: a daily cap, and a share of the runs at once ─────


def _today() -> datetime:
    return datetime.now(timezone.utc).date()


async def count_message(db: AsyncSession, widget: AgentWidget) -> tuple[bool, int]:
    """Count one message against today's cap. (allowed, messages today incl.
    this one). Atomic: an upsert that only counts while under the cap. The
    caller commits it with the run (or rolls both back)."""
    limit = widget.daily_limit or DEFAULT_DAILY_LIMIT
    stmt = pg_insert(WidgetUsage).values(widget_id=widget.id, day=_today(), messages=1)
    stmt = stmt.on_conflict_do_update(
        index_elements=[WidgetUsage.widget_id, WidgetUsage.day],
        set_={"messages": WidgetUsage.messages + 1},
        where=WidgetUsage.messages < limit,
    ).returning(WidgetUsage.messages)
    counted = (await db.execute(stmt)).scalar_one_or_none()
    if counted is None:  # already at the cap: nothing counted
        return False, limit
    return True, counted


async def notify_usage(db: AsyncSession, widget: AgentWidget, agent_name: str, messages: int) -> None:
    """Tell the owner once at 80% of today's cap and once at the cap. The caller commits."""
    limit = widget.daily_limit or DEFAULT_DAILY_LIMIT
    reached = max((p for p in NOTIFY_AT if messages * 100 >= limit * p), default=0)
    if not reached:
        return
    told = (await db.execute(
        update(WidgetUsage).where(WidgetUsage.widget_id == widget.id, WidgetUsage.day == _today(),
                                  WidgetUsage.notified < reached)
        .values(notified=reached).returning(WidgetUsage.widget_id))).scalar_one_or_none()
    if told is None:
        return
    name = html_escape(agent_name[:80])
    if reached >= 100:
        title, body = (f"Widget of {name} reached today's limit",
                       f"It took {limit} messages today, its daily limit. Visitors are told to try again "
                       "later until tomorrow (UTC). You can raise the limit in the Widget tab.")
    else:
        title, body = (f"Widget of {name} is at {reached}% of today's limit",
                       f"{messages} of {limit} messages today.")
    db.add(Notification(user_id=widget.user_id, agent_id=widget.agent_id, event="widget_limit",
                        title=title[:200], body=body[:500]))


async def widget_runs_full(db: AsyncSession, owner_id: str, runs_at_once: int) -> bool:
    """Widget runs already hold their share of the owner's runs at once."""
    held = (await db.execute(select(func.count()).select_from(Run).where(
        Run.user_id == owner_id, Run.origin == WIDGET_ORIGIN, Run.parent_run_id.is_(None),
        Run.status.in_(RunStatus.COUNTED)))).scalar_one()
    return held >= max(1, int(runs_at_once * RUNS_AT_ONCE_SHARE))


# ── Where: framing and callers ───────────────────────────────


def frame_ancestors(domains: list[str] | None) -> str:
    """The embed page's CSP: framed by the widget's domains (and their
    subdomains, over https) and by this app (the Widget tab's preview), or
    anywhere when no domain is set."""
    if not domains:
        return "frame-ancestors *"
    sources = []
    for d in domains:
        sources += [f"https://{d}", f"https://*.{d}"]
    return "frame-ancestors " + " ".join([*sources, _app_origin()])


def _app_origin() -> str:
    from app.config import get_settings
    url = urlparse(get_settings().FRONTEND_URL)
    return f"{url.scheme}://{url.netloc}"


def from_embed_page(origin: str | None, host: str | None) -> bool:
    """A browser request made by the embed page itself: its Origin is this
    server's own (the page is served from here). Anything else — another
    site's script — is not the widget."""
    if not origin or not host:
        return False
    return urlparse(origin).netloc.lower() == host.lower()


async def run_for_stream(db: AsyncSession, widget_key: str, run_id: str, token_hash: str) -> Run | None:
    """The run a widget's stream may show: a run of the conversation of the
    visitor holding this token, on this widget — never another visitor's,
    nor any other run of its owner's."""
    return (await db.execute(
        select(Run)
        .join(ChatMessage, ChatMessage.run_id == Run.id)
        .join(WidgetVisitor, WidgetVisitor.chat_session_id == ChatMessage.session_id)
        .join(AgentWidget, and_(
            AgentWidget.id == WidgetVisitor.widget_id, AgentWidget.agent_id == Run.agent_id,
            AgentWidget.user_id == Run.user_id, AgentWidget.widget_key == widget_key,
            AgentWidget.is_active.is_(True),
        ))
        .where(Run.id == run_id, Run.origin == WIDGET_ORIGIN, Run.parent_run_id.is_(None),
               WidgetVisitor.token_hash == token_hash)
    )).scalar_one_or_none()


# What a visitor's browser is sent of a run: the answer's text, and how it
# ended — never tool calls, tool results, steps or the owner's errors
# (credits, plan, model).
SORRY = "Sorry, I couldn't answer that just now. Please try again later."


def visitor_done(status: str, result: str | None) -> str:
    ok = status == RunStatus.SUCCESS
    return json.dumps({"event": "done", "data": {
        "status": "success" if ok else "error", "result": (result or "") if ok else SORRY}})


def visitor_event(event: dict) -> str | None:
    """One run event as the visitor may see it, or None (not shown)."""
    kind, data = event.get("event"), event.get("data") or {}
    if kind == "text_delta":
        return json.dumps({"event": "text_delta", "seq": event.get("seq"),
                           "data": {"chunk": str(data.get("chunk") or "")}})
    if kind == "done":
        return visitor_done(str(data.get("status") or ""), data.get("result"))
    if kind == "error":
        return visitor_done(RunStatus.ERROR, None)
    return None


# ── The public look, cached (every page view of the owner's site asks) ──

CONFIG_TTL = 300  # seconds; widget changes drop it at once
_MISSING = {"missing": True}


def _config_key(widget_key: str) -> str:
    return f"widget:public:{widget_key}"


async def public_view(db: AsyncSession, widget_key: str) -> dict | None:
    """What anyone may know of an active widget: its agent's name, its look and
    the domains that may frame it. From Redis when there, else the database
    (a missing key is remembered too, briefly, so made-up keys stay cheap)."""
    from app.core.redis_client import get_redis
    key = _config_key(widget_key)
    try:
        redis = await get_redis()
        cached = await redis.get(key)
        if cached:
            view = json.loads(cached)
            return None if view.get("missing") else view
    except Exception:
        redis = None
        logger.debug("widget_config_cache_unavailable", exc_info=True)
    row = (await db.execute(
        select(AgentWidget.config, AgentWidget.allowed_domains, Agent.name)
        .join(Agent, Agent.id == AgentWidget.agent_id)
        .where(AgentWidget.widget_key == widget_key, AgentWidget.is_active.is_(True), Agent.is_active.is_(True))
    )).one_or_none()
    view = {"agent_name": row.name, "config": row.config, "domains": row.allowed_domains or []} if row else None
    if redis is not None:
        try:
            await redis.set(key, json.dumps(view or _MISSING), ex=CONFIG_TTL if view else 60)
        except Exception:
            logger.debug("widget_config_cache_set_failed", exc_info=True)
    return view


async def forget_public_view(*widget_keys: str | None) -> None:
    """A widget changed (look, domains, on/off, key, deleted): drop what was cached."""
    keys = [_config_key(k) for k in widget_keys if k]
    if not keys:
        return
    try:
        from app.core.redis_client import get_redis
        await (await get_redis()).delete(*keys)
    except Exception:
        logger.warning("widget_config_cache_forget_failed count=%d", len(keys), exc_info=True)


async def forget_agent_views(db: AsyncSession, agent_id: str) -> None:
    """The agent was renamed or deleted: its widgets' cached look goes too."""
    keys = (await db.execute(select(AgentWidget.widget_key).where(AgentWidget.agent_id == agent_id))).scalars().all()
    await forget_public_view(*keys)


# ── Visitors and their conversations ─────────────────────────

VISITOR_DAILY_LIMIT = 50
CONVERSATION_MAX_TURNS = 50
CONVERSATION_IDLE = timedelta(hours=24)
VISITOR_RETENTION_DAYS = 90
# What the embed page makes: 32 random bytes, base64url (43 characters).
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{43,128}$")


def token_hash(token: str | None) -> str | None:
    """The stored form of a visitor's token, or None if it isn't one."""
    if not token or not _TOKEN.match(token):
        return None
    return hashlib.sha256(token.encode()).hexdigest()


async def count_visitor(db: AsyncSession, widget_id: str, hashed: str) -> WidgetVisitor | None:
    """Count one message of this visitor today (the visitor is made on their
    first message), or None if they reached VISITOR_DAILY_LIMIT. Atomic: an
    upsert that only counts while under the limit. The caller commits."""
    today = _today()
    stmt = pg_insert(WidgetVisitor).values(
        id=str(uuid.uuid4()), widget_id=widget_id, token_hash=hashed, day=today, messages_today=1)
    stmt = stmt.on_conflict_do_update(
        index_elements=[WidgetVisitor.widget_id, WidgetVisitor.token_hash],
        set_={
            # A new day starts again at 1.
            "messages_today": case((WidgetVisitor.day == today, WidgetVisitor.messages_today + 1), else_=1),
            "day": today,
            "last_seen_at": func.now(),
        },
        where=WidgetVisitor.day.is_distinct_from(today) | (WidgetVisitor.messages_today < VISITOR_DAILY_LIMIT),
    ).returning(WidgetVisitor.id)
    visitor_id = (await db.execute(stmt)).scalar_one_or_none()
    if visitor_id is None:
        return None
    return await db.get(WidgetVisitor, visitor_id, populate_existing=True)


async def conversation_for(db: AsyncSession, visitor: WidgetVisitor, agent_id: str,
                           owner_id: str) -> tuple[ChatSession, bool]:
    """The visitor's conversation, or a new one (first message, or after
    CONVERSATION_MAX_TURNS turns or CONVERSATION_IDLE of silence, or the owner
    deleted it). (session, new). Flushed, not committed."""
    session = await db.get(ChatSession, visitor.chat_session_id) if visitor.chat_session_id else None
    if (session is not None and session.agent_id == agent_id and session.user_id == owner_id
            and await _still_open(db, session)):
        return session, False
    session = ChatSession(agent_id=agent_id, user_id=owner_id, origin=WIDGET_ORIGIN, title="Visitor")
    db.add(session)
    await db.flush()
    visitor.chat_session_id = session.id
    return session, True


async def _still_open(db: AsyncSession, session: ChatSession) -> bool:
    last = session.last_message_at or session.created_at
    if last is not None and datetime.now(timezone.utc) - last >= CONVERSATION_IDLE:
        return False
    # A turn is two messages (the visitor's at N, the answer at N+1) —
    # message_count counts both, and only once the answer is written.
    top = (await db.execute(select(func.coalesce(func.max(ChatMessage.sequence), 0))
                            .where(ChatMessage.session_id == session.id))).scalar()
    return (top + 1) // 2 < CONVERSATION_MAX_TURNS


async def visitor_conversation(db: AsyncSession, widget_key: str, hashed: str, limit: int = 100) -> list[dict]:
    """The visitor's current conversation as their browser may show it again:
    their messages, the answers (an unfinished one with its run, to stream;
    a failed one as SORRY). Empty when there is none, or it is over."""
    found = (await db.execute(
        select(ChatSession, AgentWidget.config)
        .join(WidgetVisitor, WidgetVisitor.chat_session_id == ChatSession.id)
        .join(AgentWidget, and_(AgentWidget.id == WidgetVisitor.widget_id, AgentWidget.widget_key == widget_key,
                                AgentWidget.is_active.is_(True)))
        .where(WidgetVisitor.token_hash == hashed)
    )).one_or_none()
    if found is None or not await _still_open(db, found[0]):
        return []
    row, config = found
    show_sources = bool((config or {}).get("show_sources"))
    rows = (await db.execute(
        select(ChatMessage.role, ChatMessage.content, ChatMessage.run_id, ChatMessage.sources, Run.status,
               Run.visitor_rating)
        .outerjoin(Run, Run.id == ChatMessage.run_id)
        .where(ChatMessage.session_id == row.id)
        .order_by(ChatMessage.sequence.desc()).limit(limit)
    )).all()
    out = []
    for role, content, run_id, sources, run_status, rating in reversed(rows):
        if role == "user":
            out.append({"role": "user", "content": content})
        elif run_status == RunStatus.SUCCESS:
            # run_id: to rate it (the visitor streamed it by that id already).
            answer = {"role": "assistant", "content": content, "run_id": run_id, "rating": rating}
            if show_sources and sources:
                answer["sources"] = visitor_sources(sources)
            out.append(answer)
        elif run_status in RunStatus.TERMINAL:  # the page says it in the widget's language
            out.append({"role": "assistant", "content": SORRY, "failed": True})
        else:  # still being answered: the page streams it
            out.append({"role": "assistant", "content": content or "", "pending": True, "run_id": run_id})
    return out


async def rate(db: AsyncSession, widget_key: str, hashed: str, run_id: str, rating: int) -> str:
    """The visitor's thumbs up (1) / down (-1) / none (0) on an answer of their
    own conversation: "ok", "not_found" or "not_done". Kept in
    Run.visitor_rating, apart from the owner's rating. The caller commits."""
    run = await run_for_stream(db, widget_key, run_id, hashed)
    if run is None:
        return "not_found"
    if run.status != RunStatus.SUCCESS:
        return "not_done"
    run.visitor_rating = rating or None
    return "ok"


def visitor_sources(sources: list[dict]) -> list[dict]:
    """What a visitor may see of an answer's sources: a title, and a web
    page's https link — never the text, nor where it is kept."""
    out, seen = [], set()
    for src in sources[:10]:
        title = str(src.get("title") or src.get("filename") or "").strip()[:200]
        url = src.get("url")
        url = url if isinstance(url, str) and url.startswith("https://") and len(url) <= 2048 else None
        if title and (title, url) not in seen:
            seen.add((title, url))
            out.append({"title": title, **({"url": url} if url else {})})
    return out


async def stats(db: AsyncSession, widget: AgentWidget) -> dict:
    """The Widget tab's counts: messages today, conversations, visitors (90 days)."""
    today = (await db.execute(select(WidgetUsage.messages).where(
        WidgetUsage.widget_id == widget.id, WidgetUsage.day == _today()))).scalar_one_or_none()
    conversations = (await db.execute(select(func.count()).select_from(ChatSession).where(
        ChatSession.agent_id == widget.agent_id, ChatSession.user_id == widget.user_id,
        ChatSession.origin == WIDGET_ORIGIN))).scalar_one()
    visitors = (await db.execute(select(func.count()).select_from(WidgetVisitor).where(
        WidgetVisitor.widget_id == widget.id))).scalar_one()
    return {"messages_today": today or 0, "conversations": conversations, "visitors": visitors}


async def prune(db: AsyncSession) -> tuple[int, int]:
    """Visitors silent for VISITOR_RETENTION_DAYS and day counts older than
    that. Their conversations stay for the owner. The caller commits."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=VISITOR_RETENTION_DAYS)
    visitors = (await db.execute(sa_delete(WidgetVisitor).where(WidgetVisitor.last_seen_at < cutoff))).rowcount or 0
    days = (await db.execute(sa_delete(WidgetUsage).where(WidgetUsage.day < cutoff.date()))).rowcount or 0
    return visitors, days


# ── Organizations ────────────────────────────────────────────


async def disable_for_org_exit(db: AsyncSession, org_id: str, user_id: str) -> int:
    """Someone left an organization: their widgets on its agents stop. The caller commits."""
    off = (await db.execute(
        update(AgentWidget).where(
            AgentWidget.user_id == user_id, AgentWidget.is_active.is_(True),
            AgentWidget.agent_id.in_(select(Agent.id).where(Agent.org_id == org_id)),
        ).values(is_active=False).returning(AgentWidget.widget_key))).scalars().all()
    if off:
        logger.info("widgets_disabled_org_exit org=%s user=%s count=%d", org_id, user_id, len(off))
        await forget_public_view(*off)
    return len(off)
