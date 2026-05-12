"""Admin chat session monitoring endpoints."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.chat import ChatMessage, ChatSession
from app.models.user import User

router = APIRouter()

_SORT_COLUMNS = {
    "title": ChatSession.title,
    "message_count": ChatSession.message_count,
    "total_tokens": ChatSession.total_tokens,
    "total_cost": ChatSession.total_cost,
    "last_message_at": ChatSession.last_message_at,
    "created_at": ChatSession.created_at,
    "updated_at": ChatSession.updated_at,
}


@router.get("")
async def list_sessions(
    search: str | None = Query(None, max_length=200, description="Search by title or owner email"),
    user_id: str | None = Query(None),
    agent_id: str | None = Query(None),
    created_from: datetime | None = Query(None),
    created_to: datetime | None = Query(None),
    sort_by: Literal["title", "message_count", "total_tokens", "total_cost", "last_message_at", "created_at", "updated_at"] = Query("updated_at"),
    sort_order: Literal["asc", "desc"] = Query("desc"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all chat sessions across users with filters."""
    conditions = []
    if user_id:
        conditions.append(ChatSession.user_id == user_id)
    if agent_id:
        conditions.append(ChatSession.agent_id == agent_id)
    if created_from:
        conditions.append(ChatSession.created_at >= created_from)
    if created_to:
        conditions.append(ChatSession.created_at <= created_to)
    if search:
        like = f"%{search}%"
        conditions.append(or_(
            ChatSession.title.ilike(like),
            User.email.ilike(like),
        ))

    where = and_(*conditions) if conditions else None

    base = (
        select(ChatSession, User.email.label("user_email"), Agent.name.label("agent_name"))
        .outerjoin(User, User.id == ChatSession.user_id)
        .outerjoin(Agent, Agent.id == ChatSession.agent_id)
    )
    if where is not None:
        base = base.where(where)

    count_stmt = select(func.count()).select_from(ChatSession)
    if where is not None:
        count_stmt = count_stmt.outerjoin(User, User.id == ChatSession.user_id).where(where)
    total = (await db.execute(count_stmt)).scalar() or 0

    sort_col = _SORT_COLUMNS.get(sort_by, ChatSession.updated_at)
    order_clause = sort_col.asc() if sort_order == "asc" else sort_col.desc()
    rows = (await db.execute(
        base.order_by(order_clause, ChatSession.id.desc())
        .offset((page - 1) * limit).limit(limit)
    )).all()

    items = []
    for session, user_email, agent_name in rows:
        items.append({
            "id": session.id,
            "agent_id": session.agent_id,
            "agent_name": agent_name,
            "user_id": session.user_id,
            "user_email": user_email,
            "title": session.title,
            "message_count": session.message_count,
            "total_tokens": session.total_tokens,
            "total_cost": float(session.total_cost or 0),
            "last_message_at": session.last_message_at,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
        })

    import math
    total_pages = math.ceil(total / limit) if total > 0 else 1
    return {
        "status": "success",
        "data": items,
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
    }


@router.get("/{session_id}")
async def get_session(
    session_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get chat session with all messages (admin view)."""
    result = await db.execute(
        select(ChatSession, User.email.label("user_email"), Agent.name.label("agent_name"))
        .outerjoin(User, User.id == ChatSession.user_id)
        .outerjoin(Agent, Agent.id == ChatSession.agent_id)
        .where(ChatSession.id == session_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SESSION_NOT_FOUND", "message": "Chat session not found"},
        )
    session, user_email, agent_name = row

    msg_result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.sequence.asc())
    )
    messages = msg_result.scalars().all()

    return {
        "status": "success",
        "data": {
            "id": session.id,
            "agent_id": session.agent_id,
            "agent_name": agent_name,
            "user_id": session.user_id,
            "user_email": user_email,
            "title": session.title,
            "message_count": session.message_count,
            "total_tokens": session.total_tokens,
            "total_cost": float(session.total_cost or 0),
            "last_message_at": session.last_message_at,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
            "messages": [
                {
                    "id": m.id,
                    "sequence": m.sequence,
                    "role": m.role,
                    "content": m.content,
                    "run_id": m.run_id,
                    "tokens": m.tokens,
                    "cost": float(m.cost or 0),
                    "error": m.error,
                    "created_at": m.created_at,
                }
                for m in messages
            ],
        },
    }
