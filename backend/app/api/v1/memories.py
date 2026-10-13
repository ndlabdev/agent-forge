"""An agent's memory, as its owner sees and edits it (core/memory.py).

Notes are written here by people who may edit the agent. Saved runs from
before 2026-10-13 (``legacy``) can be read, deleted, or kept as a note — they
are never used as they are.
"""

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_single_step_agent, require_scope
from app.core import embeddings, memory
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit
from app.models.agent import Agent
from app.models.agent_memory import AgentMemory
from app.models.user import User
from app.schemas.memory import MemoryListResponse, MemoryOut, NoteCreate, NoteUpdate
from app.utils.pagination import decode_cursor, encode_cursor
from app.utils.query_helpers import escape_like

logger = logging.getLogger(__name__)

router = APIRouter()

Kind = Literal["note", "legacy"]


async def _agent(agent_id: str, user: User, db: AsyncSession) -> Agent:
    return await get_single_step_agent(agent_id, user.id, db, user=user)


async def _writing(user: User) -> None:
    await check_rate_limit(f"rl:memory_write:{user.id}", limit=60, window_seconds=60)


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, {"code": "MEMORY_NOT_FOUND", "message": "Memory not found"})


async def _counts(db: AsyncSession, agent_id: str) -> dict[str, int]:
    rows = (await db.execute(
        select(AgentMemory.kind, func.count()).where(AgentMemory.agent_id == agent_id).group_by(AgentMemory.kind)
    )).all()
    counts = {"note": 0, "legacy": 0}
    counts.update({kind: n for kind, n in rows if kind in counts})
    return counts


async def _lock_notes(db: AsyncSession, agent: Agent) -> None:
    """Writes of one agent's notes one at a time, so two at once can't both
    pass the limits below."""
    await db.execute(select(Agent.id).where(Agent.id == agent.id).with_for_update())


async def _check_room(db: AsyncSession, agent_id: str, *, adding: bool, pinning: bool, content: str | None,
                      except_id: str | None = None) -> None:
    base = (AgentMemory.agent_id == agent_id, AgentMemory.kind == "note")
    if except_id:
        base = (*base, AgentMemory.id != except_id)
    if adding:
        n = (await db.execute(select(func.count()).select_from(AgentMemory).where(*base))).scalar() or 0
        if n >= memory.NOTES_PER_AGENT:
            raise HTTPException(status.HTTP_409_CONFLICT, {"code": "TOO_MANY_NOTES", "message":
                f"An agent can have up to {memory.NOTES_PER_AGENT} notes. Delete one first."})
    if pinning:
        n = (await db.execute(select(func.count()).select_from(AgentMemory)
                              .where(*base, AgentMemory.pinned.is_(True)))).scalar() or 0
        if n >= memory.PINNED_PER_AGENT:
            raise HTTPException(status.HTTP_409_CONFLICT, {"code": "TOO_MANY_PINNED", "message":
                f"Up to {memory.PINNED_PER_AGENT} notes can be used on every run."})
    if content is not None:
        same = (await db.execute(select(AgentMemory.id).where(
            *base, func.lower(func.btrim(AgentMemory.content)) == content.strip().lower()).limit(1))).scalar_one_or_none()
        if same:
            raise HTTPException(status.HTTP_409_CONFLICT, {"code": "NOTE_EXISTS", "message": "This note is already there."})


@router.get("/{agent_id}/memories", summary="List an agent's notes, or its saved runs from before", response_model=MemoryListResponse)
async def list_memories(
    agent_id: str,
    kind: Kind = Query(default="note"),
    q: str | None = Query(default=None, max_length=200),
    cursor: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _agent(agent_id, current_user, db)

    where = [AgentMemory.agent_id == agent_id, AgentMemory.kind == kind]
    if q and q.strip():
        where.append(AgentMemory.content.ilike(f"%{escape_like(q.strip())}%", escape="\\"))
    total = (await db.execute(select(func.count()).select_from(AgentMemory).where(*where))).scalar() or 0

    # Notes: pinned first, then oldest first (the order they are used in).
    # Saved runs: newest first.
    if kind == "note":
        order = (AgentMemory.pinned.desc(), AgentMemory.created_at.asc(), AgentMemory.id.asc())
    else:
        order = (AgentMemory.created_at.desc(), AgentMemory.id.desc())
    query = select(AgentMemory).where(*where).order_by(*order).limit(limit + 1)
    if cursor:
        # Notes are few (≤ 200): an offset cursor is enough. Saved runs page by time.
        if kind == "note":
            try:
                query = query.offset(max(0, int(cursor)))
            except ValueError:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "BAD_CURSOR", "message": "Invalid cursor"})
        else:
            ts, cid = decode_cursor(cursor)
            query = query.where(or_(AgentMemory.created_at < ts, and_(AgentMemory.created_at == ts, AgentMemory.id < cid)))

    rows = (await db.execute(query)).scalars().all()
    items = rows[:limit]
    next_cursor = None
    if len(rows) > limit and items:
        next_cursor = (str((int(cursor) if cursor else 0) + limit) if kind == "note"
                       else encode_cursor(items[-1].created_at, items[-1].id))
    return {
        "status": "success",
        "data": [MemoryOut.model_validate(m).model_dump() for m in items],
        "meta": {"next_cursor": next_cursor, "total": total, "counts": await _counts(db, agent_id)},
    }


@router.post("/{agent_id}/memories", status_code=status.HTTP_201_CREATED, summary="Add a note")
async def add_note(
    agent_id: str,
    body: NoteCreate,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _writing(current_user)
    agent = await _agent(agent_id, current_user, db)
    vector, model = await memory.vector_of(body.content)
    await _lock_notes(db, agent)
    await _check_room(db, agent.id, adding=True, pinning=body.pinned, content=body.content)
    row = AgentMemory(agent_id=agent.id, content=body.content, kind="note", source="owner",
                      pinned=body.pinned, memory_type="note", embedding=vector, embedding_model=model)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {"status": "success", "data": MemoryOut.model_validate(row).model_dump()}


@router.patch("/{agent_id}/memories/{memory_id}", summary="Change a note")
async def change_note(
    agent_id: str,
    memory_id: str,
    body: NoteUpdate,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _writing(current_user)
    agent = await _agent(agent_id, current_user, db)
    vector = model = None
    if body.content is not None:
        vector, model = await memory.vector_of(body.content)
    await _lock_notes(db, agent)
    row = (await db.execute(select(AgentMemory).where(
        AgentMemory.id == memory_id, AgentMemory.agent_id == agent.id, AgentMemory.kind == "note"))).scalar_one_or_none()
    if not row:
        raise _not_found()
    content = body.content if body.content is not None and body.content != row.content else None
    await _check_room(db, agent.id, adding=False, pinning=bool(body.pinned) and not row.pinned,
                      content=content, except_id=row.id)
    if body.pinned is not None:
        row.pinned = body.pinned
    if content is not None:
        row.content, row.embedding, row.embedding_model = content, vector, model
    await db.commit()
    await db.refresh(row)
    return {"status": "success", "data": MemoryOut.model_validate(row).model_dump()}


@router.post("/{agent_id}/memories/{memory_id}/keep", summary="Keep a saved run from before as a note")
async def keep_as_note(
    agent_id: str,
    memory_id: str,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The owner read it and chose to keep it: it becomes a note, used for
    everyone from now on — so it is the owner's to check first."""
    await _writing(current_user)
    agent = await _agent(agent_id, current_user, db)
    found = select(AgentMemory).where(
        AgentMemory.id == memory_id, AgentMemory.agent_id == agent.id, AgentMemory.kind == "legacy")
    row = (await db.execute(found)).scalar_one_or_none()
    if not row:
        raise _not_found()
    content = row.content[:memory.NOTE_CHARS].strip()
    vector, model = row.embedding, row.embedding_model
    if model != embeddings.model_id():
        vector, model = await memory.vector_of(content)
    await _lock_notes(db, agent)
    row = (await db.execute(found)).scalar_one_or_none()  # deleted meanwhile?
    if not row:
        raise _not_found()
    await _check_room(db, agent.id, adding=True, pinning=False, content=content)
    row.kind, row.source, row.content, row.expires_at, row.memory_type = "note", "owner", content, None, "note"
    row.embedding, row.embedding_model = vector, model
    await db.commit()
    await db.refresh(row)
    return {"status": "success", "data": MemoryOut.model_validate(row).model_dump()}


@router.delete("/{agent_id}/memories/{memory_id}", status_code=204, summary="Delete a note or a saved run")
async def delete_memory(
    agent_id: str,
    memory_id: str,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _writing(current_user)
    agent = await _agent(agent_id, current_user, db)
    gone = (await db.execute(delete(AgentMemory).where(
        AgentMemory.id == memory_id, AgentMemory.agent_id == agent.id,
        AgentMemory.kind.in_(("note", "legacy"))).returning(AgentMemory.id))).scalar_one_or_none()
    if not gone:
        raise _not_found()
    await db.commit()


@router.delete("/{agent_id}/memories", status_code=204, summary="Delete all notes, or all saved runs")
async def clear_memories(
    agent_id: str,
    kind: Kind = Query(..., description="What to delete — required, so nothing is cleared by accident"),
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _writing(current_user)
    agent = await _agent(agent_id, current_user, db)
    await db.execute(delete(AgentMemory).where(AgentMemory.agent_id == agent.id, AgentMemory.kind == kind))
    await db.commit()
    logger.info("memories_cleared agent=%s kind=%s user=%s", agent.id, kind, current_user.id)
