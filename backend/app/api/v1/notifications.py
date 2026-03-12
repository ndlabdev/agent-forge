from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select, update, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import NotificationOut
from app.schemas.responses import NotificationListResponse, UnreadCountResponse
from app.utils.pagination import encode_cursor, decode_cursor

router = APIRouter()


@router.get(
    "",
    summary="List notifications for the current user",
    response_model=NotificationListResponse,
)
async def list_notifications(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    unread_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    base = Notification.user_id == current_user.id

    # Single query for both total and unread counts
    counts = (await db.execute(
        select(
            func.count().label("total"),
            func.count(case((Notification.is_read == False, 1))).label("unread"),  # noqa: E712
        ).select_from(Notification).where(base)
    )).one()
    total, unread = counts.total, counts.unread

    filters = [base]
    if unread_only:
        filters.append(Notification.is_read == False)  # noqa: E712

    query = (
        select(Notification)
        .where(*filters)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit + 1)
    )

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Notification.created_at < cursor_ts,
                and_(Notification.created_at == cursor_ts, Notification.id < cursor_id),
            )
        )

    result = await db.execute(query)
    notifications = result.scalars().all()

    has_more = len(notifications) > limit
    items = notifications[:limit]
    next_cursor = encode_cursor(items[-1].created_at, items[-1].id) if has_more and items else None

    return {
        "status": "success",
        "data": [NotificationOut.model_validate(n).model_dump() for n in items],
        "meta": {"next_cursor": next_cursor, "total": total, "unread": unread},
    }


@router.get(
    "/unread-count",
    summary="Get unread notification count",
    response_model=UnreadCountResponse,
)
async def unread_count(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    count = (await db.execute(
        select(func.count()).select_from(Notification).where(
            Notification.user_id == current_user.id,
            Notification.is_read == False,  # noqa: E712
        )
    )).scalar() or 0

    return {"status": "success", "data": {"count": count}}


# Static route MUST come before dynamic /{notification_id} route
@router.patch(
    "/read-all",
    summary="Mark all notifications as read",
)
async def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await db.execute(
        update(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.is_read == False,  # noqa: E712
        )
        .values(is_read=True)
    )
    await db.commit()

    return {"status": "success", "message": "All notifications marked as read"}


@router.patch(
    "/{notification_id}/read",
    summary="Mark a notification as read",
)
async def mark_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == current_user.id,
        )
    )
    notification = result.scalar_one_or_none()
    if not notification:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Notification not found"},
        )

    notification.is_read = True
    await db.commit()

    return {"status": "success", "message": "Notification marked as read"}
