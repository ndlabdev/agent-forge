"""What MCP and A2A share: who is calling, which agents they may reach, starting
a turn (through the same path as the web app's chat, so credits, plan limits,
BYOK and concurrency apply unchanged), waiting for it and reading its result.

A call is always a chat turn: the conversation it belongs to is the handle a
caller passes back to continue (MCP `conversation_id`, A2A `contextId`).
Conversations started from outside are tagged with their origin and kept out
of the web app's chat sidebar; their runs show the origin on the run page.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent_access import Access, accessible_agents
from app.config import get_settings
from app.models.agent import Agent
from app.models.chat import ChatMessage, ChatSession
from app.models.platform_api_key import PlatformApiKey
from app.models.run import Run, RunStatus
from app.models.user import User

logger = logging.getLogger(__name__)

MAX_TASK_CHARS = 10_000
_TOOL_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


class AuthError(Exception):
    def __init__(self, status: int, code: str, message: str, scope: str | None = None) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.scope = status, code, message, scope


class CallError(Exception):
    """A business failure the caller's model can act on (no credits, plan
    limit, too many runs…): MCP returns it as an `isError` tool result, A2A
    as a failed task — never as a protocol error."""


@dataclass
class Caller:
    user: User
    scopes: list[str]
    key_id: str
    agent_ids: list[str] | None = None
    extra: dict = field(default_factory=dict)

    def require(self, scope: str) -> None:
        if scope not in self.scopes:
            raise AuthError(403, "INSUFFICIENT_SCOPE", f"This API key needs the '{scope}' scope.", scope=scope)


async def authenticate(request: Request, db: AsyncSession) -> Caller:
    """A platform API key, as `Authorization: Bearer af_…` (what MCP clients
    send) or `X-API-Key`. Web session tokens are not accepted here."""
    from app.api.deps import _authenticate_api_key

    key = request.headers.get("x-api-key") or ""
    auth = request.headers.get("authorization") or ""
    if not key and auth.lower().startswith("bearer "):
        key = auth[7:].strip()
    if not key:
        raise AuthError(401, "AUTH_REQUIRED", "Send a platform API key: 'Authorization: Bearer af_…'.")
    if not key.startswith("af_"):
        raise AuthError(401, "INVALID_API_KEY", "Use a platform API key (Settings → API keys), not a session token.")
    try:
        user = await _authenticate_api_key(key, request, db)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        raise AuthError(401, detail.get("code", "INVALID_API_KEY"), detail.get("message", "Invalid API key")) from exc
    key_row = await db.get(PlatformApiKey, request.state.api_key_id)
    return Caller(user=user, scopes=list(key_row.scopes or []), key_id=key_row.id, agent_ids=key_row.agent_ids)


def origin_allowed(request: Request) -> bool:
    """MCP: a present, unknown Origin is a DNS-rebinding attempt (403).
    Non-browser clients send none."""
    origin = request.headers.get("origin")
    if not origin:
        return True
    allowed = {o.rstrip("/") for o in get_settings().ALLOWED_ORIGINS}
    public = get_settings().PUBLIC_API_URL.rstrip("/")
    return origin.rstrip("/") in allowed or (public and public.startswith(origin.rstrip("/")))


def public_base(request: Request) -> str:
    """Base URL outside clients use for this API."""
    configured = get_settings().PUBLIC_API_URL.rstrip("/")
    if configured:
        return configured
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}"


# ── agents ───────────────────────────────────────────────────


def slug_tool_name(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = _TOOL_NAME.sub("_", ascii_name.strip().lower()).strip("_.-")
    return (slug or "agent")[:64]


def interop_of(agent: Agent) -> dict:
    return agent.interop or {}


async def exposed_agents(db: AsyncSession, caller: Caller, protocol: str, agent_id: str | None = None) -> list[Agent]:
    """Agents the caller may reach over *protocol* ("mcp" | "a2a"), in a stable
    order: the owner's own active agents opened to that protocol, narrowed to
    the key's agent list."""
    query = select(Agent).where(
        accessible_agents(caller.user.id, Access.USE), Agent.is_active.is_(True),
        Agent.interop[protocol].as_boolean().is_(True),
    ).order_by(Agent.created_at, Agent.id)
    if agent_id:
        query = query.where(Agent.id == agent_id)
    agents = list((await db.execute(query)).scalars().all())
    if caller.agent_ids is not None:
        agents = [a for a in agents if a.id in caller.agent_ids]
    return agents


def tool_names(agents: list[Agent]) -> dict[str, Agent]:
    """name → agent, unique and deterministic (a clash gets a suffix)."""
    out: dict[str, Agent] = {}
    for a in agents:
        base = slug_tool_name(interop_of(a).get("tool_name") or a.name)
        name, n = base, 2
        while name in out or name == "get_run_result":
            name, n = f"{base}_{n}", n + 1
        out[name] = a
    return out


# ── running ──────────────────────────────────────────────────


@dataclass
class Turn:
    run_id: str
    conversation_id: str


async def start_turn(
    db: AsyncSession, caller: Caller, agent: Agent, task: str, *, origin: str,
    conversation_id: str | None = None, research_depth: str | None = None,
) -> Turn:
    """One message to *agent*, as a chat turn (new conversation, or the one the
    caller continues). Plan, credit and concurrency failures → CallError."""
    from app.api.v1.chat import _send_message_core
    from app.core.rate_limit import check_rate_limit

    task = (task or "").strip()
    if not task:
        raise CallError("The task is empty — say what the agent should do.")
    if len(task) > MAX_TASK_CHARS:
        raise CallError(f"The task is too long ({len(task)} characters; at most {MAX_TASK_CHARS}).")
    try:
        await check_rate_limit(f"rl:run:{caller.user.id}", limit=10, window_seconds=60)
        await check_rate_limit(f"rl:interop_key:{caller.key_id}", limit=30, window_seconds=60)
    except HTTPException as exc:
        raise CallError("Too many calls right now — wait a minute and try again.") from exc

    if conversation_id:
        session = await db.get(ChatSession, conversation_id)
        if not session or session.user_id != caller.user.id or session.agent_id != agent.id:
            raise CallError("Unknown conversation_id for this agent — leave it out to start a new conversation.")
    else:
        title = task.splitlines()[0][:80] or "Conversation"
        session = ChatSession(agent_id=agent.id, user_id=caller.user.id, title=title, origin=origin)
        db.add(session)
        await db.commit()

    research = {"depth": research_depth, "include_kb": True} if research_depth else None
    try:
        out = await _send_message_core(session.id, task, None, caller.user, db, research=research, origin=origin)
    except HTTPException as exc:
        await db.rollback()
        detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
        raise CallError(detail.get("message") or "The agent could not start.") from exc
    return Turn(run_id=out["data"]["run_id"], conversation_id=session.id)


ProgressFn = Callable[[str, dict], Awaitable[None]]


async def wait_for_run(run_id: str, timeout: float, on_event: ProgressFn | None = None) -> bool:
    """Wait until the run finishes (True) or *timeout* passes (False),
    forwarding its live events. Subscribes first, then checks the database,
    so a run that finished in between isn't missed."""
    from app.core.database import AsyncSessionFactory
    from app.core.redis_client import get_pubsub_redis

    async def finished() -> bool:
        async with AsyncSessionFactory() as db:
            status = (await db.execute(select(Run.status).where(Run.id == run_id))).scalar_one_or_none()
        return status in RunStatus.TERMINAL or status == RunStatus.WAITING_APPROVAL or status is None

    deadline = time.monotonic() + timeout
    redis = await get_pubsub_redis()
    async with redis.pubsub() as ps:
        await ps.subscribe(f"run:{run_id}")
        if await finished():
            return True
        while (left := deadline - time.monotonic()) > 0:
            try:
                msg = await asyncio.wait_for(ps.get_message(ignore_subscribe_messages=True, timeout=min(left, 5)),
                                             timeout=min(left, 5) + 1)
            except TimeoutError:
                msg = None
            if msg is None:
                if await finished():  # missed event / pub-sub hiccup
                    return True
                continue
            try:
                payload = json.loads(msg["data"])
            except (TypeError, ValueError):
                continue
            event = payload.get("event")
            if event == "done":
                return True
            if on_event and event:
                try:
                    await on_event(event, payload.get("data") or {})
                except Exception:
                    logger.debug("interop_progress_emit_failed", exc_info=True)
    return await finished()


def progress_message(event: str, data: dict) -> str | None:
    """A short human line for a live run event (None = not worth reporting)."""
    if event == "research_progress":
        return str(data.get("message") or "Researching…")[:200]
    if event == "tool_call":
        tool = data.get("tool") or "a tool"
        return {"web_search": "Searching the web…", "search_knowledge": "Searching the knowledge base…",
                "deep_research": "Running a research…", "web_scrape": "Reading a web page…",
                "create_artifact": "Making a visual…", "update_artifact": "Updating a visual…"}.get(tool, f"Using {tool}…")
    if event == "step_start":
        return "Thinking…"
    if event == "pipeline_progress" and data.get("event") == "step_start":
        return f"Working on step {data.get('step')}…"
    return None


async def run_result(db: AsyncSession, run_id: str, user_id: str, base_url: str) -> dict:
    """The structured result of a run the caller owns (any status)."""
    run = (await db.execute(select(Run).where(Run.id == run_id, Run.user_id == user_id))).scalar_one_or_none()
    if run is None:
        raise CallError("Unknown run_id.")
    conversation_id = (await db.execute(
        select(ChatMessage.session_id).where(ChatMessage.run_id == run.id)
    )).scalar_one_or_none()
    status = {RunStatus.SUCCESS: "completed", RunStatus.ERROR: "failed", RunStatus.TIMEOUT: "failed",
              RunStatus.CANCELLED: "cancelled", RunStatus.WAITING_APPROVAL: "waiting_approval"}.get(run.status, "running")
    sources = [
        {k: v for k, v in {"id": s.get("id"), "title": s.get("title") or s.get("filename"),
                           "url": s.get("url"), "snippet": (s.get("snippet") or "")[:300] or None}.items() if v}
        for s in run.sources or []
    ]
    files = [{"filename": a.get("filename"), "media_type": a.get("content_type"), "size": a.get("size")}
             for a in run.attachments or [] if a.get("source") == "tool"]
    frontend = get_settings().FRONTEND_URL.rstrip("/")
    return {
        "run_id": run.id,
        "status": status,
        "answer": run.result if status == "completed" else None,
        # Structured output: the typed answer (agents with an output schema).
        "output": run.output if status == "completed" else None,
        "error": run.error_message if status == "failed" else None,
        "sources": sources,
        "files": files,
        "credits_used": run.credits_used or 0,
        "conversation_id": conversation_id,
        "run_url": f"{frontend}/runs/{run.id}",
    }


def answer_text(result: dict) -> str:
    """The result as text a model reads well: the answer, then its sources."""
    if result["status"] == "completed":
        parts = [result["answer"] or ""]
        if result["sources"]:
            parts.append("Sources:\n" + "\n".join(
                f"[{s.get('id', '')}] {s.get('title', '')}" + (f" — {s['url']}" if s.get("url") else "")
                for s in result["sources"]))
        if result["files"]:
            parts.append("Files (open the run to download): " + ", ".join(f["filename"] for f in result["files"]))
        parts.append(f"(run_id: {result['run_id']} · conversation_id: {result['conversation_id']})")
        return "\n\n".join(p for p in parts if p)
    if result["status"] == "failed":
        return f"The agent run failed: {result['error'] or 'unknown error'} (run_id: {result['run_id']})"
    if result["status"] == "waiting_approval":
        return (f"The run is waiting for a human approval in Heedpilot ({result['run_url']}). "
                f"Call get_run_result with run_id {result['run_id']} later.")
    return (f"The agent is still working (run_id: {result['run_id']}). Call the get_run_result tool with this run_id "
            "in a little while to get the answer.")
