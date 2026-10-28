import logging
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.audit_log import AuditLog
from app.models.user import User
from app.utils import audit
from app.utils.pagination import decode_cursor, encode_cursor
from app.utils.user_agent import describe

logger = logging.getLogger(__name__)

router = APIRouter()


def _in_groups(groups: list[str]) -> list:
    if not groups:
        return []
    bad = [g for g in groups if g not in audit.GROUPS]
    if bad:
        raise HTTPException(422, {"code": "BAD_GROUP", "message": f"Group is one of {', '.join(audit.GROUPS)}"})
    actions = [a for g in groups for a in audit.actions_in(g)]
    if "security" in groups:  # kinds not in the catalogue (old rows) are shown under Security
        return [or_(AuditLog.action.in_(actions), AuditLog.action.not_in(list(audit.KINDS)))]
    return [AuditLog.action.in_(actions)]


@router.get("", summary="List audit log entries")
async def list_audit_logs(
    cursor: str | None = Query(None, max_length=200),
    group: list[str] = Query(default=[], max_length=6, description="One or more of security | signin | tools | agents | prompts | org"),
    action: str | None = Query(None, max_length=50),
    tz: str = Query("UTC", max_length=64, description="The viewer's time zone: what a day is"),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Your security log, newest first, repeats put together (docs/SETTINGS_PLAN.md
    S2): the same event, from the same address and browser, with the same
    details, on the same day in *tz* — one item, with how many and when the
    first and last were. Each says what it is (label, group, icon, tone) and
    the device ("Chrome on macOS")."""
    try:
        ZoneInfo(tz)
    except Exception:
        raise HTTPException(422, {"code": "BAD_TIMEZONE", "message": "Unknown time zone"})
    where = [AuditLog.user_id == current_user.id, *_in_groups(group)]
    if action:
        where.append(AuditLog.action == action)

    day = func.date(func.timezone(tz, AuditLog.created_at)).label("day")
    key = (AuditLog.action, AuditLog.ip_address, AuditLog.user_agent, AuditLog.details, day)
    order = (AuditLog.created_at.desc(), AuditLog.id.desc())
    grouped = (
        select(*key, func.count().label("n"),
               func.max(AuditLog.created_at).label("latest"),
               func.min(AuditLog.created_at).label("first"),
               (func.array_agg(aggregate_order_by(AuditLog.id, *order)))[1].label("latest_id"))
        .where(*where).group_by(*key)
    ).subquery()
    query = select(grouped).order_by(grouped.c.latest.desc(), grouped.c.latest_id.desc()).limit(limit + 1)
    if cursor:
        ts, cid = decode_cursor(cursor)
        query = query.where(or_(grouped.c.latest < ts, and_(grouped.c.latest == ts, grouped.c.latest_id < cid)))
    rows = (await db.execute(query)).all()
    more = len(rows) > limit
    rows = rows[:limit]

    items = []
    for r in rows:
        kind = audit.kind_of(r.action)
        items.append({
            "id": r.latest_id, "action": r.action, "group": kind.group, "label": kind.label,
            "icon": kind.icon, "tone": kind.tone, "details": r.details,
            "ip_address": r.ip_address, "device": describe(r.user_agent),
            "count": r.n, "first_at": r.first, "created_at": r.latest, "day": r.day.isoformat(),
        })

    counts = dict.fromkeys(audit.GROUPS, 0)
    for act, n in (await db.execute(
            select(AuditLog.action, func.count()).where(AuditLog.user_id == current_user.id)
            .group_by(AuditLog.action))).all():
        counts[audit.kind_of(act).group] += n
    return {
        "status": "success",
        "data": items,
        "meta": {"next_cursor": encode_cursor(rows[-1].latest, rows[-1].latest_id) if more and rows else None,
                 "groups": counts, "total": sum(counts.values())},
    }


@router.get("/kinds", summary="The kinds of events in your security log")
async def list_kinds(current_user: User = Depends(get_current_user)) -> dict:
    return {"status": "success", "data": {
        "groups": [{"id": g, "label": label} for g, label in audit.GROUPS.items()],
        "kinds": [{"action": a, "group": k.group, "label": k.label, "icon": k.icon, "tone": k.tone}
                  for a, k in audit.KINDS.items()],
    }}
