"""Admin marketplace review moderation endpoints."""

import math
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.review import Review
from app.models.agent import Agent
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.schemas.admin import (
    AdminReviewDetail,
    AdminReviewOut,
    ReviewSortField,
    SortOrder,
)
from app.services import admin_service

router = APIRouter()

# Mapping of sort field enum to SQLAlchemy columns
SORT_FIELD_MAP = {
    ReviewSortField.RATING: Review.rating,
    ReviewSortField.CREATED_AT: Review.created_at,
}


@router.get("")
async def list_reviews(
    # ── Search ────────────────────────────────────────────
    search: str | None = Query(None, max_length=200, description="Search by comment text"),
    # ── Filters ───────────────────────────────────────────
    rating: int | None = Query(None, ge=1, le=5, description="Filter by rating (1-5)"),
    agent_id: str | None = Query(None, max_length=100, description="Filter by agent ID"),
    user_id: str | None = Query(None, max_length=100, description="Filter by user ID"),
    created_from: datetime | None = Query(None, description="Created after this date"),
    created_to: datetime | None = Query(None, description="Created before this date"),
    # ── Sorting ───────────────────────────────────────────
    sort_by: ReviewSortField = Query(ReviewSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    # ── Pagination ────────────────────────────────────────
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    # ── Auth ──────────────────────────────────────────────
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all marketplace reviews with advanced filtering, sorting, and pagination."""

    query = (
        select(
            Review,
            User.email.label("user_email"),
            Agent.name.label("agent_name"),
        )
        .join(User, Review.user_id == User.id)
        .join(Agent, Review.agent_id == Agent.id)
    )

    # ── Apply filters ─────────────────────────────────────
    filters = []

    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(Review.comment.ilike(pattern))

    if rating is not None:
        filters.append(Review.rating == rating)

    if agent_id:
        filters.append(Review.agent_id == agent_id)

    if user_id:
        filters.append(Review.user_id == user_id)

    if created_from is not None:
        filters.append(Review.created_at >= created_from)

    if created_to is not None:
        filters.append(Review.created_at <= created_to)

    if filters:
        query = query.where(*filters)

    # ── Total count (with filters applied) ────────────────
    count_query = select(func.count()).select_from(
        select(Review.id)
        .join(User, Review.user_id == User.id)
        .join(Agent, Review.agent_id == Agent.id)
        .subquery()
    )
    if filters:
        count_query = select(func.count()).select_from(
            select(Review.id)
            .join(User, Review.user_id == User.id)
            .join(Agent, Review.agent_id == Agent.id)
            .where(*filters)
            .subquery()
        )
    total = await db.scalar(count_query) or 0

    # ── Sorting ───────────────────────────────────────────
    sort_column = SORT_FIELD_MAP[sort_by]

    if sort_order == SortOrder.ASC:
        order_clause = sort_column.asc().nullslast()
    else:
        order_clause = sort_column.desc().nullslast()

    query = query.order_by(order_clause, Review.id.desc())

    # ── Offset pagination ─────────────────────────────────
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    reviews_out = [
        AdminReviewOut(
            id=row.Review.id,
            agent_id=row.Review.agent_id,
            agent_name=row.agent_name,
            user_id=row.Review.user_id,
            user_email=row.user_email,
            rating=row.Review.rating,
            comment=row.Review.comment,
            is_edited=row.Review.is_edited,
            created_at=row.Review.created_at,
        )
        for row in rows
    ]

    total_pages = math.ceil(total / limit) if total > 0 else 1

    return {
        "status": "success",
        "data": reviews_out,
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
    }


@router.get("/stats")
async def marketplace_stats(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get marketplace statistics: featured/public agents count."""
    public_count = await db.scalar(
        select(func.count()).select_from(
            select(Agent.id).where(Agent.is_public.is_(True), Agent.is_active.is_(True)).subquery()
        )
    ) or 0

    total_reviews = await db.scalar(
        select(func.count()).select_from(select(Review.id).subquery())
    ) or 0

    avg_rating = await db.scalar(select(func.avg(Review.rating))) or 0

    return {
        "status": "success",
        "data": {
            "public_agents": public_count,
            "total_reviews": total_reviews,
            "average_rating": round(float(avg_rating), 2),
        },
    }


@router.get("/{review_id}")
async def get_review(
    review_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get full review details."""
    result = await db.execute(
        select(
            Review,
            User.email.label("user_email"),
            Agent.name.label("agent_name"),
        )
        .join(User, Review.user_id == User.id)
        .join(Agent, Review.agent_id == Agent.id)
        .where(Review.id == review_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "REVIEW_NOT_FOUND", "message": "Review not found"},
        )

    review = row.Review
    return {
        "status": "success",
        "data": AdminReviewDetail(
            id=review.id,
            agent_id=review.agent_id,
            agent_name=row.agent_name,
            user_id=review.user_id,
            user_email=row.user_email,
            rating=review.rating,
            comment=review.comment,
            is_edited=review.is_edited,
            created_at=review.created_at,
            updated_at=review.updated_at,
        ),
    }


@router.delete("/{review_id}")
async def delete_review(
    review_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Delete an inappropriate review."""
    result = await db.execute(select(Review).where(Review.id == review_id))
    review = result.scalar_one_or_none()
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "REVIEW_NOT_FOUND", "message": "Review not found"},
        )

    changes = {
        "agent_id": review.agent_id,
        "user_id": review.user_id,
        "rating": review.rating,
        "comment": review.comment,
    }

    await db.delete(review)
    await db.flush()

    await admin_service.record_admin_action(
        db, admin.id, "delete_review", "review", review_id,
        request=request, changes=changes,
    )

    return {"status": "success", "message": "Review deleted"}
