import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.audit_log import AuditLogOut
from app.schemas.responses import AuditLogListResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("", summary="List audit log entries", response_model=AuditLogListResponse)
async def list_audit_logs(
    cursor: str | None = Query(None),
    action: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return paginated audit log entries for the current user."""
    base_filter = AuditLog.user_id == current_user.id

    query = (
        select(AuditLog)
        .where(base_filter)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    )
    if action:
        query = query.where(AuditLog.action == action)

    if cursor:
        cursor_entry = await db.get(AuditLog, cursor)
        if cursor_entry:
            query = query.where(
                (AuditLog.created_at < cursor_entry.created_at)
                | (
                    (AuditLog.created_at == cursor_entry.created_at)
                    & (AuditLog.id < cursor_entry.id)
                )
            )

    result = await db.execute(query.limit(limit + 1))
    entries = list(result.scalars().all())

    next_cursor = entries[limit].id if len(entries) > limit else None
    entries = entries[:limit]

    count_query = select(func.count()).select_from(AuditLog).where(base_filter)
    if action:
        count_query = count_query.where(AuditLog.action == action)
    total = (await db.execute(count_query)).scalar() or 0

    return {
        "status": "success",
        "data": [AuditLogOut.model_validate(e).model_dump() for e in entries],
        "meta": {"next_cursor": next_cursor, "total": total},
    }
