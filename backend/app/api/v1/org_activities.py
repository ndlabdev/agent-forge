import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.api.deps import get_active_org, get_current_user
from app.core.database import get_db
from app.models.org_activity import OrgActivity
from app.models.user import User
from app.schemas.org_activity import OrgActivityOut
from app.utils.pagination import decode_cursor, encode_cursor

logger = logging.getLogger(__name__)

router = APIRouter()


def _apply_filters(query, event_type: str | None, target_type: str | None):
    if event_type:
        query = query.where(OrgActivity.event_type == event_type)
    if target_type:
        query = query.where(OrgActivity.target_type == target_type)
    return query


@router.get("", summary="List org activity feed")
async def list_org_activities(
    event_type: str | None = Query(None),
    target_type: str | None = Query(None),
    cursor: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    membership = await get_active_org(current_user, db)
    if not membership:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No active organization")

    _, org = membership
    org_id = org.id

    # Base query with actor join
    Actor = aliased(User, name="actor")

    query = (
        select(OrgActivity, Actor.name.label("actor_name"), Actor.avatar_url.label("actor_avatar"))
        .join(Actor, OrgActivity.actor_id == Actor.id)
        .where(OrgActivity.org_id == org_id)
        .order_by(OrgActivity.created_at.desc(), OrgActivity.id.desc())
    )

    query = _apply_filters(query, event_type, target_type)

    # Cursor pagination using shared helpers
    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            (OrgActivity.created_at < cursor_ts)
            | (
                (OrgActivity.created_at == cursor_ts)
                & (OrgActivity.id < cursor_id)
            )
        )

    result = await db.execute(query.limit(limit + 1))
    rows = list(result.all())

    has_next = len(rows) > limit
    next_cursor = encode_cursor(rows[limit][0].created_at, rows[limit][0].id) if has_next else None
    rows = rows[:limit]

    # Total count only on first page (no cursor)
    total = None
    if not cursor:
        count_query = (
            select(func.count())
            .select_from(OrgActivity)
            .where(OrgActivity.org_id == org_id)
        )
        count_query = _apply_filters(count_query, event_type, target_type)
        total = (await db.execute(count_query)).scalar() or 0

    data = []
    for activity, actor_name, actor_avatar in rows:
        out = OrgActivityOut.model_validate(activity).model_dump()
        out["actor_name"] = actor_name
        out["actor_avatar"] = actor_avatar
        data.append(out)

    return {
        "status": "success",
        "data": data,
        "meta": {"next_cursor": next_cursor, "total": total},
    }
