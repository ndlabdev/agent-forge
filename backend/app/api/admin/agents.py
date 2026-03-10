"""Admin agent moderation endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.user import User
from app.services import admin_service
from app.utils.pagination import decode_cursor, encode_cursor

router = APIRouter()


@router.get("")
async def list_agents(
    search: str | None = None,
    is_active: bool | None = None,
    is_public: bool | None = None,
    user_id: str | None = None,
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all agents across the platform."""
    query = select(Agent, User.email.label("owner_email")).join(
        User, Agent.user_id == User.id
    )

    if search:
        pattern = f"%{search}%"
        query = query.where(
            or_(Agent.name.ilike(pattern), Agent.description.ilike(pattern))
        )
    if is_active is not None:
        query = query.where(Agent.is_active == is_active)
    if is_public is not None:
        query = query.where(Agent.is_public == is_public)
    if user_id:
        query = query.where(Agent.user_id == user_id)

    if cursor:
        cursor_dt, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Agent.created_at < cursor_dt,
                (Agent.created_at == cursor_dt) & (Agent.id < cursor_id),
            )
        )

    count_query = select(func.count()).select_from(Agent)
    if search:
        pattern = f"%{search}%"
        count_query = count_query.where(
            or_(Agent.name.ilike(pattern), Agent.description.ilike(pattern))
        )
    if is_active is not None:
        count_query = count_query.where(Agent.is_active == is_active)
    if is_public is not None:
        count_query = count_query.where(Agent.is_public == is_public)
    if user_id:
        count_query = count_query.where(Agent.user_id == user_id)
    total = await db.scalar(count_query) or 0

    query = query.order_by(Agent.created_at.desc(), Agent.id.desc()).limit(limit + 1)
    result = await db.execute(query)
    rows = result.all()

    has_more = len(rows) > limit
    rows = rows[:limit]

    next_cursor = None
    if has_more and rows:
        last = rows[-1].Agent
        next_cursor = encode_cursor(last.created_at, last.id)

    return {
        "status": "success",
        "data": [
            {
                "id": row.Agent.id,
                "name": row.Agent.name,
                "description": row.Agent.description,
                "model_preference": row.Agent.model_preference,
                "is_active": row.Agent.is_active,
                "is_public": row.Agent.is_public,
                "total_runs": row.Agent.total_runs,
                "success_rate": row.Agent.success_rate,
                "clone_count": row.Agent.clone_count,
                "owner_email": row.owner_email,
                "user_id": row.Agent.user_id,
                "created_at": row.Agent.created_at,
            }
            for row in rows
        ],
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@router.patch("/{agent_id}")
async def update_agent(
    agent_id: str,
    is_active: bool | None = None,
    is_public: bool | None = None,
    request: Request = None,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Moderate an agent (deactivate, remove from marketplace)."""
    result = await db.execute(select(Agent).where(Agent.id == agent_id))
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found"},
        )

    changes = {}
    if is_active is not None and agent.is_active != is_active:
        changes["is_active"] = {"from": agent.is_active, "to": is_active}
        agent.is_active = is_active
    if is_public is not None and agent.is_public != is_public:
        changes["is_public"] = {"from": agent.is_public, "to": is_public}
        agent.is_public = is_public

    if not changes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    await db.commit()

    await admin_service.record_admin_action(
        db, admin.id, "moderate_agent", "agent", agent_id,
        request=request, changes=changes,
    )

    return {"status": "success", "message": "Agent updated"}
