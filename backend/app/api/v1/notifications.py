from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import NotificationOut
from app.schemas.responses import NotificationListResponse, UnreadCountResponse

router = APIRouter()


@router.get(
    "",
    summary="List notifications for the current user",
    response_model=NotificationListResponse,
)
async def list_notifications(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    base = Notification.user_id == current_user.id

    total = (await db.execute(
        select(func.count()).select_from(Notification).where(base)
    )).scalar() or 0

    unread = (await db.execute(
        select(func.count()).select_from(Notification).where(
            base, Notification.is_read == False  # noqa: E712
        )
    )).scalar() or 0

    offset = (page - 1) * limit
    result = await db.execute(
        select(Notification)
        .where(base)
        .order_by(Notification.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    notifications = result.scalars().all()

    return {
        "status": "success",
        "data": [NotificationOut.model_validate(n).model_dump() for n in notifications],
        "meta": {"total": total, "page": page, "limit": limit, "unread": unread},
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
