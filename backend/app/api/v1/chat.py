"""Chat Mode endpoints — multi-turn agent conversations.

A ChatSession groups ChatMessage rows. Each user message creates a Run via the
existing engine; the assistant message is a placeholder linked to that Run and
filled in by the worker. The endpoints below are thin orchestrators — credit
reservation, concurrency limits, and streaming all reuse the existing
runs.py / engine.py / workers.tasks code paths.
"""

import asyncio
import json
import logging
import uuid
from secrets import token_hex
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, WebSocket, status
from sqlalchemy import and_, func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent, require_scope
from app.core.agent_access import Access
from app.core.run_access import own_runs, visible_chats
from app.core import memory
from app.core.database import AsyncSessionFactory, get_db
from app.core.engine import TIMEOUT_SECONDS
from app.core.logging_config import request_id_var
from app.core.rate_limit import run_rate_limit
from app.models.agent import Agent
from app.models.chat import ChatMessage, ChatMessageRole, ChatSession
from app.models.run import Run, RunStatus
from app.models.user import User
from app.schemas.chat import (
    ChatMessageCreate,
    ChatMessageOut,
    ChatSendResponse,
    ChatSessionCreate,
    ChatSessionDetail,
    ChatSessionOut,
    ChatSessionUpdate,
    ChatSessionWithAgent,
)

logger = logging.getLogger(__name__)

agents_chat_router = APIRouter()
chat_router = APIRouter()

_DEFAULT_HISTORY_LIMIT = 50
_AUTO_TITLE_MAX_CHARS = 60


def _auto_title(content: str) -> str:
    """First-line truncation of the user message — fallback when no title supplied."""
    first_line = content.strip().split("\n", 1)[0]
    if len(first_line) <= _AUTO_TITLE_MAX_CHARS:
        return first_line or "New conversation"
    return first_line[:_AUTO_TITLE_MAX_CHARS - 1] + "…"


async def _get_owned_session(session_id: str, user_id: str, db: AsyncSession) -> ChatSession:
    result = await db.execute(
        # Yours, on an agent you still have access to (core/run_access): an
        # organization's chats stay its own once you leave it.
        select(ChatSession).where(and_(ChatSession.id == session_id, own_runs(user_id, ChatSession)))
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SESSION_NOT_FOUND", "message": "Chat session not found"},
        )
    return session


async def _get_visible_session(session_id: str, user_id: str, db: AsyncSession) -> ChatSession:
    """A chat to read: yours, or anyone's on an agent you manage (core/run_access).
    Writing in it, renaming or deleting it stays its own person's (_get_owned_session)."""
    session = (await db.execute(select(ChatSession).where(
        ChatSession.id == session_id, visible_chats(user_id)))).scalar_one_or_none()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SESSION_NOT_FOUND", "message": "Chat session not found"},
        )
    return session


async def _chat_by(db: AsyncSession, session: ChatSession, me: str) -> str | None:
    """Whose chat, by name, when it isn't yours (never by email address)."""
    if session.user_id == me:
        return None
    return (await db.execute(select(User.name).where(User.id == session.user_id))).scalar_one_or_none() or "a member"


def _message_out(msg: ChatMessage, ratings: dict[str, tuple] | None = None) -> dict:
    data = ChatMessageOut.model_validate(msg).model_dump()
    if ratings and msg.run_id in ratings:
        data["rating"], data["feedback"], visitor = ratings[msg.run_id]
        if visitor is not None:
            data["visitor_rating"] = visitor
    return data


async def _ratings(db: AsyncSession, messages: list[ChatMessage]) -> dict[str, tuple]:
    """{run_id: (rating, feedback, visitor_rating)} of assistant turns — a chat
    answer is rated through its run (the owner's rating: what Auto-Optimize
    learns from; a widget visitor's is shown, not learnt from)."""
    from app.models.run import Run
    ids = [m.run_id for m in messages if m.run_id and m.role == "assistant"]
    if not ids:
        return {}
    rows = (await db.execute(select(Run.id, Run.rating, Run.feedback, Run.visitor_rating)
                             .where(Run.id.in_(ids)))).all()
    return {r.id: (r.rating, r.feedback, r.visitor_rating) for r in rows}


def _session_out(session: ChatSession, agent_name: str | None = None) -> dict:
    data = ChatSessionWithAgent.model_validate(session).model_dump()
    data["agent_name"] = agent_name
    return data


# ── Session CRUD ──────────────────────────────────────────────


@agents_chat_router.post(
    "/{agent_id}/chat/sessions",
    status_code=status.HTTP_201_CREATED,
    summary="Create a new chat session",
)
async def create_session(
    agent_id: str,
    body: ChatSessionCreate,
    current_user: User = Depends(require_scope("chat:create")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.USE)
    session = ChatSession(
        agent_id=agent.id,
        user_id=current_user.id,
        title=(body.title or "New conversation").strip() or "New conversation",
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    logger.info("chat_session_created user=%s agent=%s session=%s", current_user.id, agent.id, session.id)
    return {"status": "success", "data": _session_out(session, agent.name)}


@agents_chat_router.get(
    "/{agent_id}/chat/sessions",
    summary="List chat sessions for an agent",
)
async def list_sessions(
    agent_id: str,
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(default=None),
    everyone: bool = Query(default=False, description="Everyone's chats on it — for those who manage it"),
    current_user: User = Depends(require_scope("chat:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Yours; with everyone, on an agent you manage, everyone's (core/run_access).
    await get_owned_agent(agent_id, current_user.id, db, need=Access.MANAGE if everyone else Access.USE)
    whose = true() if everyone else ChatSession.user_id == current_user.id

    stmt = (
        select(ChatSession)
        .where(and_(ChatSession.agent_id == agent_id, whose,
                    ChatSession.origin.is_(None)))  # MCP / A2A conversations stay out of the sidebar
        .order_by(ChatSession.updated_at.desc())
        .limit(limit + 1)
    )
    if cursor:
        # Cursor is the updated_at iso string of the last item in previous page
        from datetime import datetime
        try:
            cursor_dt = datetime.fromisoformat(cursor)
            stmt = stmt.where(ChatSession.updated_at < cursor_dt)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "INVALID_CURSOR", "message": "Invalid cursor"},
            )

    result = await db.execute(stmt)
    sessions = result.scalars().all()
    has_more = len(sessions) > limit
    sessions = sessions[:limit]

    next_cursor = sessions[-1].updated_at.isoformat() if (has_more and sessions) else None
    others = {s.user_id for s in sessions} - {current_user.id}
    names = dict((await db.execute(select(User.id, User.name).where(User.id.in_(others)))).all()) if others else {}
    out = []
    for s in sessions:
        item = _session_out(s)
        item["chat_by"] = (names.get(s.user_id) or "a member") if s.user_id != current_user.id else None
        out.append(item)
    return {
        "status": "success",
        "data": out,
        "next_cursor": next_cursor,
    }


@chat_router.get(
    "/sessions/{session_id}",
    summary="Get chat session detail with messages",
)
async def get_session(
    session_id: str,
    message_limit: int = Query(_DEFAULT_HISTORY_LIMIT, ge=1, le=200),
    current_user: User = Depends(require_scope("chat:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    session = await _get_visible_session(session_id, current_user.id, db)
    agent_result = await db.execute(select(Agent.name).where(Agent.id == session.agent_id))
    agent_name = agent_result.scalar_one_or_none()

    msg_result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.sequence.desc())
        .limit(message_limit)
    )
    messages = list(msg_result.scalars().all())
    messages.reverse()  # oldest first for UI

    data = ChatSessionOut.model_validate(session).model_dump()
    data["agent_name"] = agent_name
    data["chat_by"] = await _chat_by(db, session, current_user.id)
    ratings = await _ratings(db, messages)
    data["messages"] = [_message_out(m, ratings) for m in messages]
    return {"status": "success", "data": data}


@chat_router.patch(
    "/sessions/{session_id}",
    summary="Update chat session title",
)
async def update_session(
    session_id: str,
    body: ChatSessionUpdate,
    current_user: User = Depends(require_scope("chat:update")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    session = await _get_owned_session(session_id, current_user.id, db)
    session.title = body.title
    await db.commit()
    await db.refresh(session)
    return {"status": "success", "data": _session_out(session)}


@chat_router.delete(
    "/sessions/{session_id}",
    summary="Delete a chat session",
)
async def delete_session(
    session_id: str,
    current_user: User = Depends(require_scope("chat:delete")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    session = await _get_owned_session(session_id, current_user.id, db)
    await db.delete(session)
    await db.commit()
    logger.info("chat_session_deleted user=%s session=%s", current_user.id, session_id)
    return {"status": "success", "data": {"id": session_id}}


# ── Messages ──────────────────────────────────────────────────


@chat_router.get(
    "/sessions/{session_id}/messages",
    summary="List messages in a session (cursor pagination)",
)
async def list_messages(
    session_id: str,
    limit: int = Query(50, ge=1, le=200),
    before_sequence: int | None = Query(default=None, ge=1),
    current_user: User = Depends(require_scope("chat:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_visible_session(session_id, current_user.id, db)

    stmt = (
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.sequence.desc())
        .limit(limit + 1)
    )
    if before_sequence is not None:
        stmt = stmt.where(ChatMessage.sequence < before_sequence)

    result = await db.execute(stmt)
    messages = list(result.scalars().all())
    has_more = len(messages) > limit
    messages = messages[:limit]
    messages.reverse()

    next_before_sequence = messages[0].sequence if (has_more and messages) else None
    ratings = await _ratings(db, messages)
    return {
        "status": "success",
        "data": [_message_out(m, ratings) for m in messages],
        "next_before_sequence": next_before_sequence,
    }


async def _send_message_core(
    session_id: str,
    content: str,
    attachments: list[dict] | None,
    current_user: User,
    db: AsyncSession,
    run_id: str | None = None,
    research: dict | None = None,
    origin: str | None = None,
    signed_in: bool = False,
) -> dict:
    """Shared logic for both JSON and multipart message-send endpoints.

    Inserts the user ChatMessage, creates a Run (no auto-dispatch — chat fires
    its own worker), inserts the assistant placeholder, updates rollups, and
    dispatches the chat worker task. Returns the API payload.

    When *run_id* is provided, it is used for the Run row so that the storage
    directory (which the multipart endpoint pre-generates to save files into)
    matches the actual Run.id — keeps cleanup consistent with /run/upload.
    """
    from app.api.v1.runs import _preflight_and_create_run
    from app.workers.tasks import run_chat_message_task

    session = await _get_owned_session(session_id, current_user.id, db)

    # Determine next sequence atomically
    seq_result = await db.execute(
        select(func.coalesce(func.max(ChatMessage.sequence), 0)).where(
            ChatMessage.session_id == session_id
        )
    )
    next_seq = (seq_result.scalar() or 0) + 1

    user_msg = ChatMessage(
        session_id=session_id,
        sequence=next_seq,
        role=ChatMessageRole.USER,
        content=content,
        attachments=attachments,
    )
    db.add(user_msg)

    if session.message_count == 0:
        session.title = _auto_title(content)

    await db.flush()

    # Create the Run (reuses concurrency/credit/byok checks); chat dispatches
    # `run_chat_message_task` explicitly — pass auto_dispatch=False to avoid
    # the engine being executed twice for the same run.
    run = await _preflight_and_create_run(
        session.agent_id, content, current_user, db,
        attachments=attachments, run_id=run_id, debug=False, auto_dispatch=False,
        mode="research" if research else "standard", research=research, origin=origin, signed_in=signed_in,
    )

    assistant_msg = ChatMessage(
        session_id=session_id,
        sequence=next_seq + 1,
        role=ChatMessageRole.ASSISTANT,
        content="",
        run_id=run.id,
    )
    db.add(assistant_msg)

    session.message_count += 1
    session.last_message_at = user_msg.created_at or func.now()

    await db.commit()
    await db.refresh(user_msg)
    await db.refresh(assistant_msg)
    await db.refresh(session)

    # Blocking broker I/O — off the event loop.
    await asyncio.to_thread(run_chat_message_task.delay, assistant_msg.id)

    return {
        "status": "success",
        "data": ChatSendResponse(
            user_message=ChatMessageOut.model_validate(user_msg),
            assistant_message=ChatMessageOut.model_validate(assistant_msg),
            run_id=run.id,
        ).model_dump(),
    }


@chat_router.post(
    "/sessions/{session_id}/messages",
    status_code=status.HTTP_201_CREATED,
    summary="Send a user message and trigger assistant response",
    response_model=None,
)
async def send_message(
    session_id: str,
    body: ChatMessageCreate,
    request: Request,
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rate_limit),
) -> dict:
    # Optional: pull attachments from a previously-uploaded Run owned by user
    attachments: list[dict] | None = None
    if body.attachments_run_id:
        att_result = await db.execute(
            select(Run.attachments).where(
                and_(Run.id == body.attachments_run_id, own_runs(current_user.id))
            )
        )
        attachments = att_result.scalar_one_or_none()

    research = body.research.model_dump() if body.research else None
    if research and attachments:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "RESEARCH_NO_ATTACHMENTS",
                    "message": "Deep Research works from the web and knowledge bases — send it without files."},
        )
    return await _send_message_core(session_id, body.content, attachments, current_user, db, research=research,
                                    signed_in=memory.signed_in(request))


@chat_router.post(
    "/sessions/{session_id}/messages/upload",
    status_code=status.HTTP_201_CREATED,
    summary="Send a message with file attachments",
    response_model=None,
)
async def send_message_with_files(
    request: Request,
    session_id: str,
    content: str = Form(..., min_length=1, max_length=10_000),
    files: list[UploadFile] = File(...),
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rate_limit),
) -> dict:
    """Send a message with uploaded files. Mirrors the tier-aware validation
    used by /agents/{id}/run/upload — same image limits, MIME allowlist,
    storage layout."""
    import asyncio as _asyncio
    from app.config import get_settings
    from app.core.engine import (
        AUDIO_CONTENT_TYPES,
        IMAGE_CONTENT_TYPES,
        get_audio_limits,
        get_image_limits,
    )
    from app.utils.storage import save_upload, delete_run_files

    content = content.strip()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_CONTENT", "message": "Message cannot be empty"},
        )

    # Verify session ownership early (cheap)
    await _get_owned_session(session_id, current_user.id, db)

    if not files:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "NO_FILES", "message": "At least one file is required"},
        )

    settings = get_settings()
    if len(files) > settings.UPLOAD_MAX_FILES_PER_RUN:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "TOO_MANY_FILES", "message": f"Maximum {settings.UPLOAD_MAX_FILES_PER_RUN} files per message"},
        )

    # Tier-based limits (image + audio count / per-file size)
    image_limits = get_image_limits(current_user.tier)
    max_images = image_limits["max_images"]
    max_image_size_bytes = image_limits["max_image_size_mb"] * 1024 * 1024
    audio_limits = get_audio_limits(current_user.tier)
    max_audio = audio_limits["max_audio"]
    max_audio_size_bytes = audio_limits["max_audio_size_mb"] * 1024 * 1024

    image_count = sum(1 for f in files if (f.content_type or "") in IMAGE_CONTENT_TYPES)
    if image_count > max_images:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "IMAGE_LIMIT_EXCEEDED",
                "message": f"Your '{current_user.tier}' plan allows {max_images} image(s) per message.",
                "tier": current_user.tier,
                "max_images": max_images,
            },
        )
    audio_count = sum(1 for f in files if (f.content_type or "") in AUDIO_CONTENT_TYPES)
    if audio_count > max_audio:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUDIO_LIMIT_EXCEEDED",
                "message": (
                    f"Your '{current_user.tier}' plan allows {max_audio} audio file(s) per message. "
                    f"Upgrade to send audio." if max_audio == 0 else
                    f"Your '{current_user.tier}' plan allows {max_audio} audio file(s) per message."
                ),
                "tier": current_user.tier,
                "max_audio": max_audio,
            },
        )

    # Pre-generate the Run ID so storage path matches the actual Run.id — keeps
    # cleanup (delete_run_files / re-run paths) consistent with /agents/{id}/run/upload.
    run_id = str(uuid.uuid4())

    attachment_list: list[dict] = []
    try:
        for file in files:
            is_audio = (file.content_type or "") in AUDIO_CONTENT_TYPES
            is_image = (file.content_type or "") in IMAGE_CONTENT_TYPES
            # Cap the stream at the per-tier limit so a paid tier's larger image
            # cap (e.g. business 20MB) isn't clipped by the 10MB global default.
            att = await save_upload(
                current_user.id, run_id, file,
                max_bytes=max_audio_size_bytes if is_audio else max_image_size_bytes if is_image else None,
            )
            att_type = att.get("content_type", "")
            att_size = att.get("size", 0)
            if att_type in IMAGE_CONTENT_TYPES and att_size > max_image_size_bytes:
                await _asyncio.to_thread(delete_run_files, current_user.id, run_id)
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={
                        "code": "IMAGE_SIZE_EXCEEDED",
                        "message": f"Image '{att.get('filename')}' exceeds the {image_limits['max_image_size_mb']}MB limit.",
                        "tier": current_user.tier,
                        "max_image_size_mb": image_limits["max_image_size_mb"],
                    },
                )
            if att_type in AUDIO_CONTENT_TYPES and att_size > max_audio_size_bytes:
                await _asyncio.to_thread(delete_run_files, current_user.id, run_id)
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={
                        "code": "AUDIO_SIZE_EXCEEDED",
                        "message": f"Audio '{att.get('filename')}' exceeds the {audio_limits['max_audio_size_mb']}MB limit.",
                        "tier": current_user.tier,
                        "max_audio_size_mb": audio_limits["max_audio_size_mb"],
                    },
                )
            attachment_list.append(att)
    except ValueError as exc:
        await _asyncio.to_thread(delete_run_files, current_user.id, run_id)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "UPLOAD_ERROR", "message": str(exc)},
        )

    try:
        return await _send_message_core(
            session_id, content, attachment_list, current_user, db, run_id=run_id,
            signed_in=memory.signed_in(request),
        )
    except Exception:
        # Clean up orphaned files if message/run creation fails (insufficient credits etc.)
        await _asyncio.to_thread(delete_run_files, current_user.id, run_id)
        raise


# ── WebSocket ─────────────────────────────────────────────────


_DONE_STATUSES = RunStatus.TERMINAL


@chat_router.websocket("/sessions/{session_id}/ws/{run_id}")
async def chat_session_ws(
    session_id: str,
    run_id: str,
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    """Stream assistant response for a chat session's run.

    Auth via Sec-WebSocket-Protocol `bearer.<JWT>` (preferred) or `?token=`
    query (legacy). Validates session ownership and that the run belongs to
    the assistant message of this session. Reuses the engine run:{run_id}
    Redis channel.
    """
    from app.api.v1.runs import _extract_ws_token, _ws_authenticate, _ws_subscribe_and_forward

    request_id_var.set(f"chat-ws-{token_hex(6)}")
    extracted = _extract_ws_token(websocket, token)
    if not extracted:
        await websocket.close(code=4401)
        return
    user_id = await _ws_authenticate(websocket, extracted)
    if not user_id:
        return

    async with AsyncSessionFactory() as db:
        # Verify session ownership AND that this run belongs to a message in the session
        result = await db.execute(
            select(Run, ChatMessage)
            .join(ChatMessage, ChatMessage.run_id == Run.id)
            .where(
                and_(
                    Run.id == run_id,
                    own_runs(user_id),
                    ChatMessage.session_id == session_id,
                )
            )
        )
        row = result.one_or_none()
        if not row:
            await websocket.close(code=4404)
            return
        run, _msg = row

        if run.status in _DONE_STATUSES:
            payload = json.dumps({
                "event": "done",
                "data": {"status": run.status, "result": run.result or run.error_message or ""},
            })
            await websocket.send_text(payload)
            await websocket.close()
            return

    await _ws_subscribe_and_forward(websocket, f"run:{run_id}", TIMEOUT_SECONDS + 30)
