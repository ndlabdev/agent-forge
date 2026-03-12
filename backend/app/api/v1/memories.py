import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.memory import get_chroma_client, collection_name
from app.models.agent import Agent
from app.models.agent_memory import AgentMemory
from app.models.user import User
from app.schemas.memory import MemoryListResponse, MemoryOut
from app.utils.pagination import encode_cursor, decode_cursor

logger = logging.getLogger(__name__)

router = APIRouter()


async def _verify_agent_ownership(
    agent_id: str, user: User, db: AsyncSession
) -> Agent:
    result = await db.execute(
        select(Agent).where(Agent.id == agent_id, Agent.user_id == user.id, Agent.is_active == True)  # noqa: E712
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found"},
        )
    return agent


@router.get("/{agent_id}/memories", summary="List agent memories", response_model=MemoryListResponse)
async def list_memories(
    agent_id: str,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _verify_agent_ownership(agent_id, current_user, db)

    total = (await db.execute(
        select(func.count()).select_from(AgentMemory).where(AgentMemory.agent_id == agent_id)
    )).scalar() or 0

    query = (
        select(AgentMemory)
        .where(AgentMemory.agent_id == agent_id)
        .order_by(AgentMemory.created_at.desc(), AgentMemory.id.desc())
        .limit(limit + 1)
    )

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                AgentMemory.created_at < cursor_ts,
                and_(AgentMemory.created_at == cursor_ts, AgentMemory.id < cursor_id),
            )
        )

    result = await db.execute(query)
    memories = result.scalars().all()

    has_more = len(memories) > limit
    items = memories[:limit]
    next_cursor = encode_cursor(items[-1].created_at, items[-1].id) if has_more and items else None

    return {
        "status": "success",
        "data": [MemoryOut.model_validate(m).model_dump() for m in items],
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@router.delete("/{agent_id}/memories/{memory_id}", status_code=204, summary="Delete a single memory")
async def delete_memory(
    agent_id: str,
    memory_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _verify_agent_ownership(agent_id, current_user, db)

    result = await db.execute(
        select(AgentMemory).where(
            AgentMemory.id == memory_id,
            AgentMemory.agent_id == agent_id,
        )
    )
    mem = result.scalar_one_or_none()
    if not mem:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MEMORY_NOT_FOUND", "message": "Memory not found"},
        )

    if mem.embedding_id:
        loop = asyncio.get_running_loop()

        def _delete_from_chroma():
            try:
                client = get_chroma_client()
                col = client.get_collection(collection_name(agent_id))
                col.delete(ids=[mem.embedding_id])
            except Exception:
                logger.warning("Failed to delete embedding %s from ChromaDB", mem.embedding_id)

        await loop.run_in_executor(None, _delete_from_chroma)

    await db.execute(
        delete(AgentMemory).where(AgentMemory.id == memory_id)
    )
    await db.commit()


@router.delete("/{agent_id}/memories", status_code=204, summary="Clear all agent memories")
async def clear_all_memories(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _verify_agent_ownership(agent_id, current_user, db)

    loop = asyncio.get_running_loop()

    def _delete_collection():
        try:
            client = get_chroma_client()
            client.delete_collection(collection_name(agent_id))
        except Exception:
            logger.warning("Failed to delete ChromaDB collection for agent %s", agent_id)

    await loop.run_in_executor(None, _delete_collection)

    await db.execute(
        delete(AgentMemory).where(AgentMemory.agent_id == agent_id)
    )
    await db.commit()
