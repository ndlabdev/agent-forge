"""Admin marketplace review moderation endpoints."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.review import Review
from app.models.agent import Agent
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.utils.admin_pagination import paginated_list, paginated_response
from app.schemas.admin import (
    AdminReviewDetail,
    AdminReviewOut,
    ReviewSortField,
    SortOrder,
)
from app.services import admin_service

router = APIRouter()

SORT_FIELD_MAP = {
    ReviewSortField.RATING: Review.rating,
    ReviewSortField.CREATED_AT: Review.created_at,
}


@router.get("")
async def list_reviews(
    search: str | None = Query(None, max_length=200, description="Search by comment text"),
    rating: int | None = Query(None, ge=1, le=5, description="Filter by rating (1-5)"),
    agent_id: str | None = Query(None, max_length=100, description="Filter by agent ID"),
    user_id: str | None = Query(None, max_length=100, description="Filter by user ID"),
    created_from: datetime | None = Query(None, description="Created after this date"),
    created_to: datetime | None = Query(None, description="Created before this date"),
    sort_by: ReviewSortField = Query(ReviewSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all marketplace reviews with advanced filtering, sorting, and pagination."""
    data_query = (
        select(
            Review,
            User.email.label("user_email"),
            Agent.name.label("agent_name"),
        )
        .join(User, Review.user_id == User.id)
        .join(Agent, Review.agent_id == Agent.id)
    )
    count_base = (
        select(Review.id)
        .join(User, Review.user_id == User.id)
        .join(Agent, Review.agent_id == Agent.id)
    )

    filters: list = []
    if search:
        filters.append(Review.comment.ilike(f"%{escape_like(search)}%"))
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

    rows, total = await paginated_list(
        db,
        data_query=data_query,
        count_base=count_base,
        filters=filters,
        sort_column=SORT_FIELD_MAP[sort_by],
        sort_order=sort_order,
        tiebreaker=Review.id,
        page=page,
        limit=limit,
    )

    items = [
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

    return paginated_response(items, page=page, limit=limit, total=total)


@router.get("/stats")
async def marketplace_stats(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get marketplace statistics: public agents count, reviews, avg rating."""
    result = await db.execute(
        select(
            func.count(Review.id).label("total_reviews"),
            func.coalesce(func.avg(Review.rating), 0).label("avg_rating"),
            func.count(
                case((Agent.is_public.is_(True) & Agent.is_active.is_(True), Agent.id))
            ).label("public_agents"),
        )
        .select_from(Review)
        .outerjoin(Agent, Review.agent_id == Agent.id)
    )
    row = result.one()

    return {
        "status": "success",
        "data": {
            "public_agents": row.public_agents,
            "total_reviews": row.total_reviews,
            "average_rating": round(float(row.avg_rating), 2),
        },
    }


@router.get("/{review_id}")
async def get_review(
    review_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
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
) -> dict:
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

    agent_id = review.agent_id
    await db.delete(review)
    await db.flush()

    # Recompute the agent's denormalized avg_rating / review_count — the
    # user-facing delete does this; without it moderation leaves stale aggregates.
    from app.api.v1.reviews import _refresh_agent_rating
    await _refresh_agent_rating(agent_id, db)

    await admin_service.record_admin_action(
        db, admin.id, "delete_review", "review", review_id,
        request=request, changes=changes,
    )

    return {"status": "success", "message": "Review deleted"}
