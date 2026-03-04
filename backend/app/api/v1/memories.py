import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.memory import get_chroma_client, collection_name
from app.models.agent import Agent
from app.models.agent_memory import AgentMemory
from app.models.user import User
from app.schemas.memory import MemoryListResponse, MemoryOut

router = APIRouter()


async def _verify_agent_ownership(
    agent_id: str, user: User, db: AsyncSession
) -> Agent:
    result = await db.execute(
        select(Agent).where(Agent.id == agent_id, Agent.user_id == user.id)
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
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _verify_agent_ownership(agent_id, current_user, db)

    # Count total
    count_q = select(func.count()).select_from(AgentMemory).where(
        AgentMemory.agent_id == agent_id
    )
    total = (await db.execute(count_q)).scalar() or 0

    # Fetch page
    offset = (page - 1) * limit
    q = (
        select(AgentMemory)
        .where(AgentMemory.agent_id == agent_id)
        .order_by(AgentMemory.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(q)
    memories = result.scalars().all()

    return MemoryListResponse(
        data=[MemoryOut.model_validate(m) for m in memories],
        total=total,
    )


@router.delete("/{agent_id}/memories/{memory_id}", status_code=204, summary="Delete a single memory")
async def delete_memory(
    agent_id: str,
    memory_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _verify_agent_ownership(agent_id, current_user, db)

    # Find the memory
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

    # Delete from ChromaDB if has embedding
    if mem.embedding_id:
        loop = asyncio.get_running_loop()

        def _delete_from_chroma():
            try:
                client = get_chroma_client()
                col = client.get_collection(collection_name(agent_id))
                col.delete(ids=[mem.embedding_id])
            except Exception:
                pass  # ChromaDB failure is non-fatal

        await loop.run_in_executor(None, _delete_from_chroma)

    # Delete from PostgreSQL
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

    # Delete ChromaDB collection
    loop = asyncio.get_running_loop()

    def _delete_collection():
        try:
            client = get_chroma_client()
            client.delete_collection(collection_name(agent_id))
        except Exception:
            pass

    await loop.run_in_executor(None, _delete_collection)

    # Delete all from PostgreSQL
    await db.execute(
        delete(AgentMemory).where(AgentMemory.agent_id == agent_id)
    )
    await db.commit()
