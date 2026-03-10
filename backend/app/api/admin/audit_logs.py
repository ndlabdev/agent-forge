"""Admin audit log endpoints — view all user and admin audit logs."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.admin_audit_log import AdminAuditLog
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.admin import AdminAuditLogOut
from app.utils.pagination import decode_cursor, encode_cursor

router = APIRouter()


@router.get("/user-events")
async def list_user_audit_logs(
    user_id: str | None = None,
    action: str | None = None,
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all user security events across the platform."""
    query = select(AuditLog, User.email.label("user_email")).join(
        User, AuditLog.user_id == User.id
    )

    if user_id:
        query = query.where(AuditLog.user_id == user_id)
    if action:
        query = query.where(AuditLog.action == action)

    if cursor:
        cursor_dt, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                AuditLog.created_at < cursor_dt,
                (AuditLog.created_at == cursor_dt) & (AuditLog.id < cursor_id),
            )
        )

    count_query = select(func.count()).select_from(AuditLog)
    if user_id:
        count_query = count_query.where(AuditLog.user_id == user_id)
    if action:
        count_query = count_query.where(AuditLog.action == action)
    total = await db.scalar(count_query) or 0

    query = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit + 1)
    result = await db.execute(query)
    rows = result.all()

    has_more = len(rows) > limit
    rows = rows[:limit]

    next_cursor = None
    if has_more and rows:
        last = rows[-1].AuditLog
        next_cursor = encode_cursor(last.created_at, last.id)

    return {
        "status": "success",
        "data": [
            {
                "id": row.AuditLog.id,
                "user_id": row.AuditLog.user_id,
                "user_email": row.user_email,
                "action": row.AuditLog.action,
                "ip_address": row.AuditLog.ip_address,
                "user_agent": row.AuditLog.user_agent,
                "details": row.AuditLog.details,
                "created_at": row.AuditLog.created_at,
            }
            for row in rows
        ],
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@router.get("/admin-actions")
async def list_admin_audit_logs(
    admin_id: str | None = None,
    action: str | None = None,
    target_type: str | None = None,
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all admin actions."""
    query = select(AdminAuditLog, User.email.label("admin_email")).join(
        User, AdminAuditLog.admin_id == User.id
    )

    if admin_id:
        query = query.where(AdminAuditLog.admin_id == admin_id)
    if action:
        query = query.where(AdminAuditLog.action == action)
    if target_type:
        query = query.where(AdminAuditLog.target_type == target_type)

    if cursor:
        cursor_dt, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                AdminAuditLog.created_at < cursor_dt,
                (AdminAuditLog.created_at == cursor_dt) & (AdminAuditLog.id < cursor_id),
            )
        )

    count_query = select(func.count()).select_from(AdminAuditLog)
    if admin_id:
        count_query = count_query.where(AdminAuditLog.admin_id == admin_id)
    if action:
        count_query = count_query.where(AdminAuditLog.action == action)
    if target_type:
        count_query = count_query.where(AdminAuditLog.target_type == target_type)
    total = await db.scalar(count_query) or 0

    query = query.order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc()).limit(limit + 1)
    result = await db.execute(query)
    rows = result.all()

    has_more = len(rows) > limit
    rows = rows[:limit]

    next_cursor = None
    if has_more and rows:
        last = rows[-1].AdminAuditLog
        next_cursor = encode_cursor(last.created_at, last.id)

    return {
        "status": "success",
        "data": [
            AdminAuditLogOut(
                id=row.AdminAuditLog.id,
                admin_id=row.AdminAuditLog.admin_id,
                admin_email=row.admin_email,
                action=row.AdminAuditLog.action,
                target_type=row.AdminAuditLog.target_type,
                target_id=row.AdminAuditLog.target_id,
                changes=row.AdminAuditLog.changes,
                ip_address=row.AdminAuditLog.ip_address,
                created_at=row.AdminAuditLog.created_at,
            )
            for row in rows
        ],
        "meta": {"next_cursor": next_cursor, "total": total},
    }
