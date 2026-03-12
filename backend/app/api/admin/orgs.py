"""Admin organization management endpoints."""

import math
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.org_member import OrgMember
from app.models.organization import Organization
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.schemas.admin import (
    AdminOrgDetail,
    AdminOrgOut,
    AdminOrgUpdate,
    OrgSortField,
    SortOrder,
)
from app.services import admin_service

router = APIRouter()

# Correlated subqueries used across endpoints
_member_count_sq = (
    select(func.count())
    .where(OrgMember.org_id == Organization.id)
    .correlate(Organization)
    .scalar_subquery()
    .label("member_count")
)
_owner_email_sq = (
    select(User.email)
    .where(User.id == Organization.owner_id)
    .correlate(Organization)
    .scalar_subquery()
    .label("owner_email")
)

# Mapping of sort field enum to SQLAlchemy columns / expressions
SORT_FIELD_MAP = {
    OrgSortField.NAME: Organization.name,
    OrgSortField.TIER: Organization.tier,
    OrgSortField.CREDITS: Organization.credits,
    OrgSortField.MEMBER_COUNT: _member_count_sq,
    OrgSortField.CREATED_AT: Organization.created_at,
}


@router.get("")
async def list_orgs(
    # ── Search ────────────────────────────────────────────
    search: str | None = Query(None, max_length=200, description="Search by name or slug"),
    # ── Filters ───────────────────────────────────────────
    is_active: bool | None = Query(None, description="Filter by active status"),
    tier: str | None = Query(None, description="Filter by tier"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    credits_min: int | None = Query(None, ge=0, description="Minimum credits"),
    credits_max: int | None = Query(None, ge=0, description="Maximum credits"),
    members_min: int | None = Query(None, ge=0, description="Minimum member count"),
    members_max: int | None = Query(None, ge=0, description="Maximum member count"),
    created_from: datetime | None = Query(None, description="Created after this date"),
    created_to: datetime | None = Query(None, description="Created before this date"),
    # ── Sorting ───────────────────────────────────────────
    sort_by: OrgSortField = Query(OrgSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    # ── Pagination ────────────────────────────────────────
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    # ── Auth ──────────────────────────────────────────────
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all organizations with advanced filtering, sorting, and pagination."""

    query = select(Organization, _member_count_sq, _owner_email_sq)

    # ── Apply filters ─────────────────────────────────────
    filters = []

    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(
            or_(Organization.name.ilike(pattern), Organization.slug.ilike(pattern))
        )

    if is_active is not None:
        filters.append(Organization.is_active == is_active)

    if tier:
        filters.append(Organization.tier == tier)

    if owner_email:
        filters.append(
            Organization.owner_id.in_(
                select(User.id).where(User.email.ilike(f"%{escape_like(owner_email)}%"))
            )
        )

    if credits_min is not None:
        filters.append(Organization.credits >= credits_min)

    if credits_max is not None:
        filters.append(Organization.credits <= credits_max)

    if members_min is not None:
        filters.append(_member_count_sq >= members_min)

    if members_max is not None:
        filters.append(_member_count_sq <= members_max)

    if created_from is not None:
        filters.append(Organization.created_at >= created_from)

    if created_to is not None:
        filters.append(Organization.created_at <= created_to)

    if filters:
        query = query.where(*filters)

    # ── Total count (with filters applied) ────────────────
    count_base = select(Organization.id)
    if filters:
        count_base = count_base.where(*filters)
    count_query = select(func.count()).select_from(count_base.subquery())
    total = await db.scalar(count_query) or 0

    # ── Sorting ───────────────────────────────────────────
    sort_column = SORT_FIELD_MAP[sort_by]

    if sort_order == SortOrder.ASC:
        order_clause = sort_column.asc().nullslast()
    else:
        order_clause = sort_column.desc().nullslast()

    query = query.order_by(order_clause, Organization.id.desc())

    # ── Offset pagination ─────────────────────────────────
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    rows = result.all()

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

    total_pages = math.ceil(total / limit) if total > 0 else 1

    return {
        "status": "success",
        "data": orgs_out,
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
    }


@router.get("/{org_id}")
async def get_org(
    org_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get full organization details."""
    result = await db.execute(
        select(Organization, _member_count_sq, _owner_email_sq).where(
            Organization.id == org_id
        )
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ORG_NOT_FOUND", "message": "Organization not found"},
        )

    org = row.Organization
    return {
        "status": "success",
        "data": AdminOrgDetail(
            id=org.id,
            name=org.name,
            slug=org.slug,
            tier=org.tier,
            credits=org.credits,
            is_active=org.is_active,
            owner_id=org.owner_id,
            owner_email=row.owner_email,
            member_count=row.member_count,
            stripe_customer_id=org.stripe_customer_id,
            subscription_status=org.subscription_status,
            created_at=org.created_at,
            updated_at=org.updated_at,
        ),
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

    changes = {}
    for key, value in updates.items():
        old_value = getattr(org, key)
        if old_value != value:
            changes[key] = {"from": old_value, "to": value}
            setattr(org, key, value)

    if not changes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields changed"},
        )

    await db.flush()

    await admin_service.record_admin_action(
        db, admin.id, "update_org", "org", org_id,
        request=request, changes=changes,
    )

    return {"status": "success", "message": "Organization updated"}
