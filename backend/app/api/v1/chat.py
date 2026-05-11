"""Chat Mode endpoints — multi-turn agent conversations.

A ChatSession groups ChatMessage rows. Each user message creates a Run via the
existing engine; the assistant message is a placeholder linked to that Run and
filled in by the worker. The endpoints below are thin orchestrators — credit
reservation, concurrency limits, and streaming all reuse the existing
runs.py / engine.py / workers.tasks code paths.
"""

import json
import logging
import uuid
from secrets import token_hex
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, status
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent, require_scope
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
        select(ChatSession).where(and_(ChatSession.id == session_id, ChatSession.user_id == user_id))
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SESSION_NOT_FOUND", "message": "Chat session not found"},
        )
    return session


def _message_out(msg: ChatMessage) -> dict:
    return ChatMessageOut.model_validate(msg).model_dump()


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
    agent = await get_owned_agent(agent_id, current_user.id, db)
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
    current_user: User = Depends(require_scope("chat:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Verify agent ownership
    await get_owned_agent(agent_id, current_user.id, db)

    stmt = (
        select(ChatSession)
        .where(and_(ChatSession.agent_id == agent_id, ChatSession.user_id == current_user.id))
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
    return {
        "status": "success",
        "data": [_session_out(s) for s in sessions],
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
    session = await _get_owned_session(session_id, current_user.id, db)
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
    data["messages"] = [_message_out(m) for m in messages]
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
    await _get_owned_session(session_id, current_user.id, db)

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
    return {
        "status": "success",
        "data": [_message_out(m) for m in messages],
        "next_before_sequence": next_before_sequence,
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
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rate_limit),
) -> dict:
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

    # Optional: link attachments from a previously-uploaded sandbox run id is not
    # implemented yet; left as a future enhancement (FileDropZone integration).
    attachments = None
    if body.attachments_run_id:
        # Defence-in-depth: only allow pulling attachments from a Run owned by this user
        att_result = await db.execute(
            select(Run.attachments).where(
                and_(Run.id == body.attachments_run_id, Run.user_id == current_user.id)
            )
        )
        attachments = att_result.scalar_one_or_none()

    # Insert user message
    user_msg = ChatMessage(
        session_id=session_id,
        sequence=next_seq,
        role=ChatMessageRole.USER,
        content=body.content,
        attachments=attachments,
    )
    db.add(user_msg)

    # Auto-title from first user message
    if session.message_count == 0:
        session.title = _auto_title(body.content)

    await db.flush()

    # Create the Run (reuses concurrency/credit/byok checks); chat dispatches
    # `run_chat_message_task` explicitly below — pass auto_dispatch=False to
    # avoid the engine being executed twice for the same run.
    run = await _preflight_and_create_run(
        session.agent_id, body.content, current_user, db,
        attachments=attachments, debug=False, auto_dispatch=False,
    )

    # Insert assistant placeholder
    assistant_msg = ChatMessage(
        session_id=session_id,
        sequence=next_seq + 1,
        role=ChatMessageRole.ASSISTANT,
        content="",
        run_id=run.id,
    )
    db.add(assistant_msg)

    # Update session rollups
    session.message_count += 1
    session.last_message_at = user_msg.created_at or func.now()

    await db.commit()
    await db.refresh(user_msg)
    await db.refresh(assistant_msg)
    await db.refresh(session)

    # Kick off worker; the task reads history from DB and runs the engine
    run_chat_message_task.delay(assistant_msg.id)

    return {
        "status": "success",
        "data": ChatSendResponse(
            user_message=ChatMessageOut.model_validate(user_msg),
            assistant_message=ChatMessageOut.model_validate(assistant_msg),
            run_id=run.id,
        ).model_dump(),
    }


# ── WebSocket ─────────────────────────────────────────────────


_DONE_STATUSES = RunStatus.TERMINAL


@chat_router.websocket("/sessions/{session_id}/ws/{run_id}")
async def chat_session_ws(
    session_id: str,
    run_id: str,
    websocket: WebSocket,
    token: str = Query(...),
) -> None:
    """Stream assistant response for a chat session's run.

    Auth via JWT in query (same pattern as runs WS). Validates session ownership
    and that the run belongs to the assistant message of this session. Reuses
    the existing engine `run:{run_id}` Redis channel.
    """
    from app.api.v1.runs import _ws_authenticate, _ws_subscribe_and_forward

    request_id_var.set(f"chat-ws-{token_hex(6)}")
    user_id = await _ws_authenticate(websocket, token)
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
                    Run.user_id == user_id,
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
