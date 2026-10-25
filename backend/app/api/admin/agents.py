"""Admin agent moderation endpoints."""

import math
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.agent_trash import restorable_until, restore_agent
from app.core.database import get_db
from app.models.agent import Agent
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.schemas.admin import (
    AdminAgentDetail,
    AdminAgentOut,
    AdminAgentUpdate,
    AgentSortField,
    SortOrder,
)
from app.services import admin_service

router = APIRouter()


def _deleted(agent: Agent) -> str | None:
    """Deleted by its owner: still in their trash, or gone for good
    (docs/AGENTS_UI_PLAN.md §7). Not set for an agent an admin deactivated."""
    if agent.deleted_at is None or agent.is_active:
        return None
    if agent.purged_at is not None or restorable_until(agent.deleted_at) <= datetime.now(timezone.utc):
        return "for_good"
    return "in_trash"

# Mapping of sort field enum to SQLAlchemy columns
SORT_FIELD_MAP = {
    AgentSortField.NAME: Agent.name,
    AgentSortField.MODEL: Agent.model_preference,
    AgentSortField.TOTAL_RUNS: Agent.total_runs,
    AgentSortField.SUCCESS_RATE: Agent.success_rate,
    AgentSortField.CLONE_COUNT: Agent.clone_count,
    AgentSortField.CREATED_AT: Agent.created_at,
}


@router.get("")
async def list_agents(
    # ── Search ────────────────────────────────────────────
    search: str | None = Query(None, max_length=200, description="Search by name or description"),
    # ── Filters ───────────────────────────────────────────
    is_active: bool | None = Query(None, description="Filter by active status"),
    is_public: bool | None = Query(None, description="Filter by public/marketplace status"),
    model_preference: str | None = Query(None, description="Filter by model"),
    user_id: str | None = Query(None, description="Filter by owner user ID"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    runs_min: int | None = Query(None, ge=0, description="Minimum total runs"),
    runs_max: int | None = Query(None, ge=0, description="Maximum total runs"),
    created_from: datetime | None = Query(None, description="Created after this date"),
    created_to: datetime | None = Query(None, description="Created before this date"),
    # ── Sorting ───────────────────────────────────────────
    sort_by: AgentSortField = Query(AgentSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    # ── Pagination ────────────────────────────────────────
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    # ── Auth ──────────────────────────────────────────────
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all agents with advanced filtering, sorting, and pagination."""

    query = select(Agent, User.email.label("owner_email")).join(
        User, Agent.user_id == User.id
    )

    # ── Apply filters ─────────────────────────────────────
    filters = []

    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(
            or_(Agent.name.ilike(pattern), Agent.description.ilike(pattern))
        )

    if is_active is not None:
        filters.append(Agent.is_active == is_active)

    if is_public is not None:
        filters.append(Agent.is_public == is_public)

    if model_preference is not None:
        filters.append(Agent.model_preference == model_preference)

    if user_id:
        filters.append(Agent.user_id == user_id)

    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    if runs_min is not None:
        filters.append(Agent.total_runs >= runs_min)

    if runs_max is not None:
        filters.append(Agent.total_runs <= runs_max)

    if created_from is not None:
        filters.append(Agent.created_at >= created_from)

    if created_to is not None:
        filters.append(Agent.created_at <= created_to)

    if filters:
        query = query.where(*filters)

    # ── Total count (with filters applied) ────────────────
    count_query = select(func.count()).select_from(
        select(Agent.id).join(User, Agent.user_id == User.id).subquery()
    )
    if filters:
        count_query = select(func.count()).select_from(
            select(Agent.id).join(User, Agent.user_id == User.id).where(*filters).subquery()
        )
    total = await db.scalar(count_query) or 0

    # ── Sorting ───────────────────────────────────────────
    sort_column = SORT_FIELD_MAP[sort_by]

    if sort_order == SortOrder.ASC:
        order_clause = sort_column.asc().nullslast()
    else:
        order_clause = sort_column.desc().nullslast()

    query = query.order_by(order_clause, Agent.id.desc())

    # ── Offset pagination ─────────────────────────────────
    from app.utils.pagination import enforce_offset_cap
    enforce_offset_cap(page, limit)
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    agents_out = [
        AdminAgentOut(
            id=row.Agent.id,
            name=row.Agent.name,
            description=row.Agent.description,
            model_preference=row.Agent.model_preference,
            is_active=row.Agent.is_active,
            is_public=row.Agent.is_public,
            total_runs=row.Agent.total_runs,
            success_rate=float(row.Agent.success_rate),
            clone_count=row.Agent.clone_count,
            owner_email=row.owner_email,
            user_id=row.Agent.user_id,
            created_at=row.Agent.created_at,
            deleted=_deleted(row.Agent),
        )
        for row in rows
    ]

    total_pages = math.ceil(total / limit) if total > 0 else 1

    return {
        "status": "success",
        "data": agents_out,
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
    }


@router.get("/{agent_id}")
async def get_agent(
    agent_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get full agent details."""
    result = await db.execute(
        select(Agent, User.email.label("owner_email"))
        .join(User, Agent.user_id == User.id)
        .where(Agent.id == agent_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found"},
        )

    agent = row.Agent
    return {
        "status": "success",
        "data": AdminAgentDetail(
            id=agent.id,
            name=agent.name,
            description=agent.description,
            system_prompt=agent.system_prompt,
            model_preference=agent.model_preference,
            tools=agent.tools or [],
            max_steps=agent.max_steps,
            max_budget=float(agent.max_budget),
            is_active=agent.is_active,
            is_public=agent.is_public,
            total_runs=agent.total_runs,
            success_rate=float(agent.success_rate),
            clone_count=agent.clone_count,
            version=agent.version,
            owner_email=row.owner_email,
            user_id=agent.user_id,
            created_at=agent.created_at,
            updated_at=agent.updated_at,
            deleted=_deleted(agent),
        ),
    }


@router.patch("/{agent_id}")
async def update_agent(
    agent_id: str,
    data: AdminAgentUpdate,
    request: Request,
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

    updates = data.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    # Record changes for audit
    changes = {}
    # Turning on an agent its owner deleted: the same as their restore, so its
    # schedules come back and it leaves their trash — or, when it was deleted
    # for good, not at all (docs/AGENTS_UI_PLAN.md §7).
    if updates.get("is_active") is True and _deleted(agent):
        restored = await restore_agent(db, agent.id)   # None once it's gone for good
        if restored is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "AGENT_DELETED_FOR_GOOD",
                        "message": "Its owner deleted this agent for good; it can't be turned back on."},
            )
        changes["is_active"] = {"from": False, "to": True, "restored": True, **restored}
    for key, value in updates.items():
        old_value = getattr(agent, key)
        if old_value != value:
            changes[key] = {"from": old_value, "to": value}
            setattr(agent, key, value)

    if not changes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    await db.flush()

    await admin_service.record_admin_action(
        db, admin.id, "moderate_agent", "agent", agent_id,
        request=request, changes=changes,
    )
    if "is_active" in changes:
        # Committed above: its widgets stop (or start) answering now, not
        # when their cached look expires.
        from app.core.widgets import forget_agent_views
        await forget_agent_views(db, agent_id)

    return {"status": "success", "message": "Agent updated"}
