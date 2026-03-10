"""Admin organization management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.org_member import OrgMember
from app.models.organization import Organization
from app.models.user import User
from app.schemas.admin import AdminOrgOut, AdminOrgUpdate
from app.services import admin_service
from app.utils.pagination import decode_cursor, encode_cursor

router = APIRouter()


@router.get("")
async def list_orgs(
    search: str | None = None,
    is_active: bool | None = None,
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all organizations."""
    member_count_sq = (
        select(func.count())
        .where(OrgMember.org_id == Organization.id)
        .correlate(Organization)
        .scalar_subquery()
        .label("member_count")
    )
    owner_email_sq = (
        select(User.email)
        .where(User.id == Organization.owner_id)
        .correlate(Organization)
        .scalar_subquery()
        .label("owner_email")
    )

    query = select(Organization, member_count_sq, owner_email_sq)

    if search:
        pattern = f"%{search}%"
        query = query.where(
            or_(Organization.name.ilike(pattern), Organization.slug.ilike(pattern))
        )
    if is_active is not None:
        query = query.where(Organization.is_active == is_active)

    if cursor:
        cursor_dt, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Organization.created_at < cursor_dt,
                (Organization.created_at == cursor_dt) & (Organization.id < cursor_id),
            )
        )

    count_query = select(func.count()).select_from(Organization)
    if search:
        pattern = f"%{search}%"
        count_query = count_query.where(
            or_(Organization.name.ilike(pattern), Organization.slug.ilike(pattern))
        )
    if is_active is not None:
        count_query = count_query.where(Organization.is_active == is_active)
    total = await db.scalar(count_query) or 0

    query = query.order_by(Organization.created_at.desc(), Organization.id.desc()).limit(limit + 1)
    result = await db.execute(query)
    rows = result.all()

    has_more = len(rows) > limit
    rows = rows[:limit]

    orgs_out = [
        AdminOrgOut(
            id=row.Organization.id,
            name=row.Organization.name,
            slug=row.Organization.slug,
            tier=row.Organization.tier,
            credits=row.Organization.credits,
            is_active=row.Organization.is_active,
            owner_email=row.owner_email,
            member_count=row.member_count,
            created_at=row.Organization.created_at,
        )
        for row in rows
    ]

    next_cursor = None
    if has_more and rows:
        last = rows[-1].Organization
        next_cursor = encode_cursor(last.created_at, last.id)

    return {
        "status": "success",
        "data": orgs_out,
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@router.patch("/{org_id}")
async def update_org(
    org_id: str,
    data: AdminOrgUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update an organization's tier, credits, or status."""
    result = await db.execute(
        select(Organization).where(Organization.id == org_id)
    )
    org = result.scalar_one_or_none()
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ORG_NOT_FOUND", "message": "Organization not found"},
        )

    updates = data.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    changes = {k: {"from": getattr(org, k), "to": v} for k, v in updates.items()}

    for field, value in updates.items():
        setattr(org, field, value)
    await db.commit()

    await admin_service.record_admin_action(
        db, admin.id, "update_org", "org", org_id,
        request=request, changes=changes,
    )

    return {"status": "success", "message": "Organization updated"}
