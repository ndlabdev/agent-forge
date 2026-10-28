"""Admin audit log endpoints — view all user and admin audit logs."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.admin_audit_log import AdminAuditLog
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.admin import AdminAuditLogOut
from app.utils import audit
from app.utils.pagination import decode_cursor, encode_cursor
from app.utils.query_helpers import escape_like
from app.utils.user_agent import describe

router = APIRouter()


@router.get("/user-events")
async def list_user_audit_logs(
    user_id: str | None = Query(None, max_length=64),
    search: str | None = Query(None, max_length=100, description="Part of the person's email"),
    group: str | None = Query(None, max_length=20, description="security | signin | tools | agents | prompts | org"),
    action: str | None = Query(None, max_length=50),
    cursor: str | None = Query(None, max_length=200),
    limit: int = Query(20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Every person's security events, newest first: what each is (the same
    catalogue as Settings › Audit log) and the device as people say it."""
    where = []
    if user_id:
        where.append(AuditLog.user_id == user_id)
    if action:
        where.append(AuditLog.action == action)
    if group:
        if group not in audit.GROUPS:
            raise HTTPException(422, {"code": "BAD_GROUP", "message": f"Group is one of {', '.join(audit.GROUPS)}"})
        actions = audit.actions_in(group)
        where.append(or_(AuditLog.action.in_(actions), AuditLog.action.not_in(list(audit.KINDS)))
                     if group == "security" else AuditLog.action.in_(actions))
    if search and search.strip():
        where.append(User.email.ilike(f"%{escape_like(search.strip())}%", escape="\\"))

    query = select(AuditLog, User.email.label("user_email")).join(User, AuditLog.user_id == User.id).where(*where)
    if cursor:
        cursor_dt, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                AuditLog.created_at < cursor_dt,
                (AuditLog.created_at == cursor_dt) & (AuditLog.id < cursor_id),
            )
        )

    total = await db.scalar(
        select(func.count()).select_from(AuditLog).join(User, AuditLog.user_id == User.id).where(*where)) or 0

    query = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit + 1)
    rows = (await db.execute(query)).all()

    has_more = len(rows) > limit
    rows = rows[:limit]

    next_cursor = None
    if has_more and rows:
        last = rows[-1].AuditLog
        next_cursor = encode_cursor(last.created_at, last.id)

    data = []
    for row in rows:
        e, kind = row.AuditLog, audit.kind_of(row.AuditLog.action)
        data.append({
            "id": e.id, "user_id": e.user_id, "user_email": row.user_email, "action": e.action,
            "label": kind.label, "group": kind.group, "icon": kind.icon, "tone": kind.tone,
            "ip_address": e.ip_address, "user_agent": e.user_agent, "device": describe(e.user_agent),
            "details": e.details, "created_at": e.created_at,
        })
    return {"status": "success", "data": data, "meta": {"next_cursor": next_cursor, "total": total}}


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
