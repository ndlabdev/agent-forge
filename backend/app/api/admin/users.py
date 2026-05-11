"""Admin user management endpoints."""

import math
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db, get_read_db
from app.models.agent import Agent
from app.models.oauth_account import OAuthAccount
from app.models.run import Run
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.schemas.admin import (
    AdminUserDetail,
    AdminUserOut,
    AdminUserUpdate,
    SortOrder,
    UserSortField,
)
from app.services import admin_service, user_service

router = APIRouter()

# Mapping of sort field enum to SQLAlchemy columns/labels
SORT_FIELD_MAP = {
    UserSortField.EMAIL: User.email,
    UserSortField.NAME: User.name,
    UserSortField.TIER: User.tier,
    UserSortField.CREDITS: User.credits,
    UserSortField.CREATED_AT: User.created_at,
    UserSortField.LAST_LOGIN_AT: User.last_login_at,
}


@router.get("")
async def list_users(
    # ── Search ────────────────────────────────────────────
    search: str | None = Query(None, max_length=200, description="Search by email or name"),
    # ── Filters ───────────────────────────────────────────
    tier: str | None = Query(None, pattern=r"^(free|pro|business)$", description="Filter by tier"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    is_admin: bool | None = Query(None, description="Filter by admin status"),
    is_verified: bool | None = Query(None, description="Filter by verified status"),
    oauth_provider: str | None = Query(None, max_length=50, description="Filter by OAuth provider (google, github, etc.)"),
    credits_min: int | None = Query(None, ge=0, description="Minimum credits"),
    credits_max: int | None = Query(None, ge=0, description="Maximum credits"),
    created_from: datetime | None = Query(None, description="Created after this date (ISO 8601)"),
    created_to: datetime | None = Query(None, description="Created before this date (ISO 8601)"),
    last_login_from: datetime | None = Query(None, description="Last login after this date"),
    last_login_to: datetime | None = Query(None, description="Last login before this date"),
    has_login: bool | None = Query(None, description="Filter users who have/haven't logged in"),
    # ── Sorting ───────────────────────────────────────────
    sort_by: UserSortField = Query(UserSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    # ── Pagination ────────────────────────────────────────
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    # ── Auth ──────────────────────────────────────────────
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_read_db),
) -> dict:
    """List all users with advanced filtering, sorting, and pagination."""

    # ── Pre-aggregated subqueries (one pass each, no correlated N+1) ──
    agent_counts_sq = (
        select(
            Agent.user_id,
            func.count(Agent.id).label("total_agents"),
        )
        .group_by(Agent.user_id)
        .subquery()
    )
    run_counts_sq = (
        select(
            Run.user_id,
            func.count(Run.id).label("total_runs"),
        )
        .group_by(Run.user_id)
        .subquery()
    )

    agent_count_col = func.coalesce(agent_counts_sq.c.total_agents, 0).label("total_agents")
    run_count_col = func.coalesce(run_counts_sq.c.total_runs, 0).label("total_runs")

    query = (
        select(User, agent_count_col, run_count_col)
        .outerjoin(agent_counts_sq, User.id == agent_counts_sq.c.user_id)
        .outerjoin(run_counts_sq, User.id == run_counts_sq.c.user_id)
    )

    # ── Apply filters ─────────────────────────────────────
    filters = []

    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(or_(User.email.ilike(pattern), User.name.ilike(pattern)))

    if tier is not None:
        filters.append(User.tier == tier)

    if is_active is not None:
        filters.append(User.is_active == is_active)

    if is_admin is not None:
        filters.append(User.is_admin == is_admin)

    if is_verified is not None:
        filters.append(User.is_verified == is_verified)

    if oauth_provider is not None:
        if oauth_provider == "email":
            filters.append(~exists().where(OAuthAccount.user_id == User.id))
        else:
            filters.append(exists().where(
                OAuthAccount.user_id == User.id,
                OAuthAccount.provider == oauth_provider,
            ))

    if credits_min is not None:
        filters.append(User.credits >= credits_min)

    if credits_max is not None:
        filters.append(User.credits <= credits_max)

    if created_from is not None:
        filters.append(User.created_at >= created_from)

    if created_to is not None:
        filters.append(User.created_at <= created_to)

    if last_login_from is not None:
        filters.append(User.last_login_at >= last_login_from)

    if last_login_to is not None:
        filters.append(User.last_login_at <= last_login_to)

    if has_login is not None:
        if has_login:
            filters.append(User.last_login_at.isnot(None))
        else:
            filters.append(User.last_login_at.is_(None))

    if filters:
        query = query.where(*filters)

    # ── Total count (with filters applied) ────────────────
    count_query = select(func.count()).select_from(User)
    if filters:
        count_query = count_query.where(*filters)
    total = await db.scalar(count_query) or 0

    # ── Sorting ───────────────────────────────────────────
    if sort_by == UserSortField.TOTAL_AGENTS:
        sort_column = agent_count_col
    elif sort_by == UserSortField.TOTAL_RUNS:
        sort_column = run_count_col
    else:
        sort_column = SORT_FIELD_MAP[sort_by]

    # Handle nulls: nulls last for ASC, nulls last for DESC
    if sort_order == SortOrder.ASC:
        order_clause = sort_column.asc().nullslast()
    else:
        order_clause = sort_column.desc().nullslast()

    query = query.order_by(order_clause, User.id.desc())

    # ── Offset pagination ─────────────────────────────────
    from app.utils.pagination import enforce_offset_cap
    enforce_offset_cap(page, limit)
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    user_ids = [row.User.id for row in rows]
    providers_map = await user_service.get_oauth_providers(db, user_ids)

    users_out = [
        AdminUserOut(
            id=row.User.id,
            email=row.User.email,
            name=row.User.name,
            tier=row.User.tier,
            credits=row.User.credits,
            is_active=row.User.is_active,
            is_admin=row.User.is_admin,
            is_verified=row.User.is_verified,
            has_password=row.User.password_hash is not None,
            oauth_provider=row.User.oauth_provider,
            oauth_providers=providers_map.get(row.User.id, []),
            total_agents=row.total_agents,
            total_runs=row.total_runs,
            created_at=row.User.created_at,
            last_login_at=row.User.last_login_at,
        )
        for row in rows
    ]

    total_pages = math.ceil(total / limit) if total > 0 else 1

    return {
        "status": "success",
        "data": users_out,
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
    }


@router.get("/{user_id}")
async def get_user(
    user_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_read_db),
) -> dict:
    """Get detailed user information."""
    user_data = await user_service.get_user_with_counts(db, user_id)
    if not user_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": "User not found"},
        )

    user = user_data["user"]
    providers_map = await user_service.get_oauth_providers(db, [user.id])
    return {
        "status": "success",
        "data": AdminUserDetail(
            id=user.id,
            email=user.email,
            name=user.name,
            tier=user.tier,
            credits=user.credits,
            is_active=user.is_active,
            is_admin=user.is_admin,
            is_verified=user.is_verified,
            has_password=user.password_hash is not None,
            oauth_provider=user.oauth_provider,
            oauth_providers=providers_map.get(user.id, []),
            email_notifications=user.email_notifications,
            email_digest=user.email_digest,
            subscription_status=user.subscription_status,
            total_agents=user_data["total_agents"],
            total_runs=user_data["total_runs"],
            created_at=user.created_at,
            last_login_at=user.last_login_at,
        ),
    }


@router.patch("/{user_id}")
async def update_user(
    user_id: str,
    data: AdminUserUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Update a user's tier, credits, status, or admin flag."""
    user = await user_service.get_by_id(db, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": "User not found"},
        )

    # Prevent admin from modifying their own critical fields
    if user.id == admin.id:
        if data.is_admin is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "CANNOT_SELF_DEMOTE", "message": "You cannot remove your own admin role"},
            )
        if data.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "CANNOT_SELF_BAN", "message": "You cannot ban yourself"},
            )

    updates = data.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    # Record changes for audit
    changes = {k: {"from": getattr(user, k), "to": v} for k, v in updates.items()}

    updated_user = await user_service.update_user(db, user, updates)

    await admin_service.record_admin_action(
        db, admin.id, "update_user", "user", user_id,
        request=request, changes=changes,
    )

    user_data = await user_service.get_user_with_counts(db, updated_user.id)
    providers_map = await user_service.get_oauth_providers(db, [updated_user.id])
    return {
        "status": "success",
        "data": AdminUserOut(
            id=updated_user.id,
            email=updated_user.email,
            name=updated_user.name,
            tier=updated_user.tier,
            credits=updated_user.credits,
            is_active=updated_user.is_active,
            is_admin=updated_user.is_admin,
            is_verified=updated_user.is_verified,
            has_password=updated_user.password_hash is not None,
            oauth_provider=updated_user.oauth_provider,
            oauth_providers=providers_map.get(updated_user.id, []),
            total_agents=user_data["total_agents"] if user_data else 0,
            total_runs=user_data["total_runs"] if user_data else 0,
            created_at=updated_user.created_at,
            last_login_at=updated_user.last_login_at,
        ),
    }
