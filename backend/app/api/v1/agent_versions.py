from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func

from app.api.deps import get_current_user, get_owned_agent
from app.core.database import get_db
from app.models.agent import Agent
from app.models.agent_version import AgentVersion
from app.models.user import User
from app.schemas.agent import AgentOut
from app.schemas.agent_version import AgentVersionDiff, AgentVersionOut, AgentVersionSummary
from app.schemas.responses import (
    AgentResponse,
    AgentVersionDiffResponse,
    AgentVersionListResponse,
    AgentVersionResponse,
)
from app.utils.pagination import decode_cursor, encode_cursor

_VERSIONED_FIELDS = [
    "name", "description", "system_prompt", "model_preference",
    "tools", "max_steps", "max_budget", "is_public",
]

router = APIRouter()


@router.get(
    "/{agent_id}/versions",
    summary="List agent version history",
    response_model=AgentVersionListResponse,
)
async def list_versions(
    agent_id: str,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    query = (
        select(AgentVersion)
        .where(AgentVersion.agent_id == agent_id)
        .order_by(AgentVersion.created_at.desc(), AgentVersion.id.desc())
        .limit(limit + 1)
    )

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                AgentVersion.created_at < cursor_ts,
                and_(AgentVersion.created_at == cursor_ts, AgentVersion.id < cursor_id),
            )
        )

    total = (
        await db.execute(
            select(func.count()).select_from(AgentVersion).where(AgentVersion.agent_id == agent_id)
        )
    ).scalar() or 0

    result = await db.execute(query)
    versions = result.scalars().all()

    has_more = len(versions) > limit
    items = versions[:limit]
    next_cursor = encode_cursor(items[-1].created_at, items[-1].id) if has_more else None

    return {
        "status": "success",
        "data": [AgentVersionSummary.model_validate(v).model_dump() for v in items],
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@router.get(
    "/{agent_id}/versions/{version_number}",
    summary="Get a specific version snapshot",
    response_model=AgentVersionResponse,
)
async def get_version(
    agent_id: str,
    version_number: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentVersion).where(
            and_(AgentVersion.agent_id == agent_id, AgentVersion.version == version_number)
        )
    )
    version = result.scalar_one_or_none()
    if not version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "VERSION_NOT_FOUND", "message": f"Version {version_number} not found"},
        )

    return {
        "status": "success",
        "data": AgentVersionOut.model_validate(version).model_dump(),
    }


@router.post(
    "/{agent_id}/versions/{version_number}/restore",
    summary="Restore agent to a previous version",
    response_model=AgentResponse,
)
async def restore_version(
    agent_id: str,
    version_number: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentVersion).where(
            and_(AgentVersion.agent_id == agent_id, AgentVersion.version == version_number)
        )
    )
    old_version = result.scalar_one_or_none()
    if not old_version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "VERSION_NOT_FOUND", "message": f"Version {version_number} not found"},
        )

    # Snapshot current state before restoring
    snapshot = AgentVersion(
        agent_id=agent.id,
        version=agent.version,
        **{f: getattr(agent, f) for f in _VERSIONED_FIELDS},
    )
    db.add(snapshot)

    # Apply old version fields
    for field in _VERSIONED_FIELDS:
        setattr(agent, field, getattr(old_version, field))
    agent.version += 1

    await db.commit()
    await db.refresh(agent)

    return {
        "status": "success",
        "data": AgentOut.model_validate(agent).model_dump(),
    }


@router.get(
    "/{agent_id}/versions/{version_number}/diff",
    summary="Diff a version against current (or another version)",
    response_model=AgentVersionDiffResponse,
)
async def diff_version(
    agent_id: str,
    version_number: int,
    compare_to: int | None = Query(default=None, description="Compare to another version instead of current"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentVersion).where(
            and_(AgentVersion.agent_id == agent_id, AgentVersion.version == version_number)
        )
    )
    old_version = result.scalar_one_or_none()
    if not old_version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "VERSION_NOT_FOUND", "message": f"Version {version_number} not found"},
        )

    # Determine what to compare against
    if compare_to is not None:
        result2 = await db.execute(
            select(AgentVersion).where(
                and_(AgentVersion.agent_id == agent_id, AgentVersion.version == compare_to)
            )
        )
        new_source = result2.scalar_one_or_none()
        if not new_source:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "VERSION_NOT_FOUND", "message": f"Version {compare_to} not found"},
            )
    else:
        new_source = agent

    diffs: list[dict] = []
    for field in _VERSIONED_FIELDS:
        old_val = getattr(old_version, field)
        new_val = getattr(new_source, field)
        if old_val != new_val:
            diffs.append(AgentVersionDiff(field=field, old=old_val, new=new_val).model_dump())

    return {"status": "success", "data": diffs}
