"""Marketplace agent reviews & ratings."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.marketplace_safety import public_name
from app.core.rate_limit import check_rate_limit
from app.models.agent import Agent
from app.models.review import Review
from app.models.run import Run, RunStatus
from app.models.user import User
from app.schemas.review import ReviewCreate, ReviewOut, ReviewSummary, ReviewUpdate
from app.utils.pagination import decode_cursor, encode_cursor

router = APIRouter()


def _review_out(review: Review, reviewer_name: str | None, viewer_id: str) -> dict:
    data = ReviewOut.model_validate(review).model_dump()
    data["reviewer_name"] = public_name(reviewer_name)
    data["is_mine"] = review.user_id == viewer_id
    return data


# A review comes from someone who used the agent: a copy of it (cloned from the
# marketplace) with this many successful runs of their own (not evals).
REVIEW_AFTER_RUNS = 3


async def _has_used(db: AsyncSession, agent_id: str, user_id: str) -> bool:
    runs = (await db.execute(
        select(func.count()).select_from(Run).join(Agent, Run.agent_id == Agent.id).where(
            Agent.source_agent_id == agent_id, Agent.user_id == user_id,
            Run.user_id == user_id, Run.status == RunStatus.SUCCESS,
            Run.origin.is_distinct_from("eval"),
        )
    )).scalar() or 0
    return runs >= REVIEW_AFTER_RUNS


_PUBLIC_AGENT_FILTER = and_(Agent.is_public.is_(True), Agent.is_active.is_(True))


async def _assert_public_agent_exists(agent_id: str, db: AsyncSession) -> None:
    """Raise 404 if the agent is not public and active."""
    result = await db.execute(
        select(Agent.id).where(and_(Agent.id == agent_id, _PUBLIC_AGENT_FILTER))
    )
    if not result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Public agent not found"},
        )


async def _get_public_agent(agent_id: str, db: AsyncSession) -> Agent:
    """Fetch a public, active agent or raise 404. Use only when agent data is needed."""
    result = await db.execute(
        select(Agent).where(and_(Agent.id == agent_id, _PUBLIC_AGENT_FILTER))
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Public agent not found"},
        )
    return agent


async def _refresh_agent_rating(agent_id: str, db: AsyncSession) -> None:
    """Recompute and cache avg_rating + review_count on the agent row.

    Uses a single UPDATE with subquery to avoid race conditions.
    """
    await db.flush()  # Ensure pending inserts/deletes are visible
    sub = (
        select(
            func.coalesce(func.avg(Review.rating), 0),
            func.count(Review.id),
        ).where(Review.agent_id == agent_id)
    ).subquery()
    await db.execute(
        update(Agent)
        .where(Agent.id == agent_id)
        .values(avg_rating=func.round(sub.c[0], 2), review_count=sub.c[1])
    )


@router.get("/{agent_id}/reviews", summary="List reviews for a marketplace agent")
async def list_reviews(
    agent_id: str,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _assert_public_agent_exists(agent_id, db)

    query = (
        select(Review, User.name.label("reviewer_name"))
        .join(User, Review.user_id == User.id)
        .where(Review.agent_id == agent_id)
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(limit + 1)
    )

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Review.created_at < cursor_ts,
                and_(Review.created_at == cursor_ts, Review.id < cursor_id),
            )
        )

    result = await db.execute(query)
    rows = result.all()

    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = encode_cursor(items[-1][0].created_at, items[-1][0].id) if has_more and items else None

    data = [_review_out(review, reviewer_name, current_user.id) for review, reviewer_name in items]

    return {
        "status": "success",
        "data": data,
        "meta": {"next_cursor": next_cursor},
    }


@router.get("/{agent_id}/reviews/summary", summary="Get rating summary for a marketplace agent")
async def get_review_summary(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _assert_public_agent_exists(agent_id, db)

    # Distribution query: count per rating bucket
    dist_result = await db.execute(
        select(
            Review.rating,
            func.count(Review.id),
        )
        .where(Review.agent_id == agent_id)
        .group_by(Review.rating)
    )
    dist_rows = dist_result.all()

    distribution = {str(i): 0 for i in range(1, 6)}
    total = 0
    rating_sum = 0
    for rating_val, count in dist_rows:
        distribution[str(rating_val)] = count
        total += count
        rating_sum += rating_val * count

    avg = round(rating_sum / total, 2) if total > 0 else 0.0

    return {
        "status": "success",
        "data": ReviewSummary(
            avg_rating=avg,
            review_count=total,
            distribution=distribution,
        ).model_dump(),
    }


@router.get("/{agent_id}/reviews/mine", summary="Get current user's review for an agent")
async def get_my_review(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(Review).where(
            and_(Review.agent_id == agent_id, Review.user_id == current_user.id)
        )
    )
    review = result.scalar_one_or_none()
    if not review:
        return {"status": "success", "data": None}

    return {
        "status": "success",
        "data": _review_out(review, current_user.name, current_user.id),
    }


@router.post("/{agent_id}/reviews", status_code=status.HTTP_201_CREATED, summary="Create a review")
async def create_review(
    agent_id: str,
    body: ReviewCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Rate limit: 20 reviews per hour
    await check_rate_limit(f"rl:review:{current_user.id}", limit=20, window_seconds=3600)

    agent = await _get_public_agent(agent_id, db)

    # Cannot review your own agent
    if agent.user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "SELF_REVIEW", "message": "You cannot review your own agent"},
        )

    if not await _has_used(db, agent_id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "USE_FIRST",
                    "message": f"Reviews come from people who used the agent: clone it and run it "
                               f"successfully {REVIEW_AFTER_RUNS} times first."},
        )

    # Check for existing review (one per user per agent)
    existing = await db.execute(
        select(Review.id).where(
            and_(Review.agent_id == agent_id, Review.user_id == current_user.id)
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "ALREADY_REVIEWED", "message": "You have already reviewed this agent. Use PUT to update."},
        )

    review = Review(
        agent_id=agent_id,
        user_id=current_user.id,
        rating=body.rating,
        comment=body.comment,
    )
    db.add(review)

    # Refresh cached rating on agent
    await _refresh_agent_rating(agent_id, db)

    await db.commit()
    await db.refresh(review)

    return {
        "status": "success",
        "data": _review_out(review, current_user.name, current_user.id),
    }


@router.put("/{agent_id}/reviews/mine", summary="Update your review")
async def update_review(
    agent_id: str,
    body: ReviewUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(Review).where(
            and_(Review.agent_id == agent_id, Review.user_id == current_user.id)
        )
    )
    review = result.scalar_one_or_none()
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "REVIEW_NOT_FOUND", "message": "You have not reviewed this agent"},
        )

    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    for field, value in updates.items():
        setattr(review, field, value)
    review.is_edited = True

    # Refresh cached rating if rating changed
    if "rating" in updates:
        await _refresh_agent_rating(agent_id, db)

    await db.commit()
    await db.refresh(review)

    return {
        "status": "success",
        "data": _review_out(review, current_user.name, current_user.id),
    }


@router.delete("/{agent_id}/reviews/mine", status_code=status.HTTP_204_NO_CONTENT, summary="Delete your review")
async def delete_review(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(Review).where(
            and_(Review.agent_id == agent_id, Review.user_id == current_user.id)
        )
    )
    review = result.scalar_one_or_none()
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "REVIEW_NOT_FOUND", "message": "You have not reviewed this agent"},
        )

    await db.delete(review)

    # Refresh cached rating
    await _refresh_agent_rating(agent_id, db)

    await db.commit()
