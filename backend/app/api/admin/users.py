"""Admin user management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.run import Run
from app.models.user import User
from app.schemas.admin import AdminUserDetail, AdminUserOut, AdminUserUpdate
from app.services import admin_service, user_service
from app.utils.pagination import decode_cursor, encode_cursor

router = APIRouter()


@router.get("")
async def list_users(
    search: str | None = None,
    tier: str | None = None,
    is_active: bool | None = None,
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all users with optional filters."""
    # Count subqueries
    agent_count_sq = (
        select(func.count())
        .where(Agent.user_id == User.id)
        .correlate(User)
        .scalar_subquery()
        .label("total_agents")
    )
    run_count_sq = (
        select(func.count())
        .where(Run.user_id == User.id)
        .correlate(User)
        .scalar_subquery()
        .label("total_runs")
    )

    query = select(User, agent_count_sq, run_count_sq)

    if search:
        pattern = f"%{search}%"
        query = query.where(
            or_(User.email.ilike(pattern), User.name.ilike(pattern))
        )
    if tier:
        query = query.where(User.tier == tier)
    if is_active is not None:
        query = query.where(User.is_active == is_active)

    if cursor:
        cursor_dt, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                User.created_at < cursor_dt,
                (User.created_at == cursor_dt) & (User.id < cursor_id),
            )
        )

    # Total count (without cursor)
    count_query = select(func.count()).select_from(User)
    if search:
        pattern = f"%{search}%"
        count_query = count_query.where(
            or_(User.email.ilike(pattern), User.name.ilike(pattern))
        )
    if tier:
        count_query = count_query.where(User.tier == tier)
    if is_active is not None:
        count_query = count_query.where(User.is_active == is_active)
    total = await db.scalar(count_query) or 0

    query = query.order_by(User.created_at.desc(), User.id.desc()).limit(limit + 1)
    result = await db.execute(query)
    rows = result.all()

    has_more = len(rows) > limit
    rows = rows[:limit]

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
            oauth_provider=row.User.oauth_provider,
            total_agents=row.total_agents,
            total_runs=row.total_runs,
            created_at=row.User.created_at,
            last_login_at=row.User.last_login_at,
        )
        for row in rows
    ]

    next_cursor = None
    if has_more and rows:
        last = rows[-1].User
        next_cursor = encode_cursor(last.created_at, last.id)

    return {
        "status": "success",
        "data": users_out,
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@router.get("/{user_id}")
async def get_user(
    user_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get detailed user information."""
    user_data = await user_service.get_user_with_counts(db, user_id)
    if not user_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": "User not found"},
        )

    user = user_data["user"]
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
            oauth_provider=user.oauth_provider,
            email_notifications=user.email_notifications,
            email_digest=user.email_digest,
            stripe_customer_id=user.stripe_customer_id,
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
):
    """Update a user's tier, credits, status, or admin flag."""
    user = await user_service.get_by_id(db, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": "User not found"},
        )

    # Prevent admin from removing their own admin role
    if user.id == admin.id and data.is_admin is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "CANNOT_SELF_DEMOTE", "message": "You cannot remove your own admin role"},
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
            oauth_provider=updated_user.oauth_provider,
            total_agents=0,
            total_runs=0,
            created_at=updated_user.created_at,
            last_login_at=updated_user.last_login_at,
        ),
    }
