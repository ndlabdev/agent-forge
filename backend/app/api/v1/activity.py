"""GET /activity — the Activity page (docs/ACTIVITY_PLAN.md, core/activity)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core import activity
from app.core.dashboard import space_of
from app.core.database import get_db
from app.models.user import User
from app.utils.pagination import decode_cursor, encode_cursor

router = APIRouter()


def _bad(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {"code": "INVALID_FILTER", "message": message})


@router.get("", summary="What changed in the selected space, and its runs a day")
async def list_activity(
    period: int | None = Query(None, description="7, 30 or 90 days ending today"),
    start: date | None = Query(None, description="First day (YYYY-MM-DD), with end"),
    end: date | None = Query(None, description="Last day (YYYY-MM-DD), included"),
    tz: str = Query("UTC", max_length=64, description="The viewer's time zone (IANA), for the days"),
    kind: str | None = Query(None, max_length=20, description=", ".join(activity.KINDS)),
    agent_id: str | None = Query(None, max_length=64),
    actor_id: str | None = Query(None, max_length=64, description="One person (in an organization)"),
    cursor: str | None = Query(None, max_length=200),
    limit: int = Query(activity.PAGE, ge=1, le=activity.MAX_PAGE),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The newest changes first, *limit* at a time (``next_cursor``). The
    first page also has ``days`` (runs on each of the viewer's days that had
    any) and ``summary``: changes by kind and person, and what needs a look."""
    try:
        w = activity.window_of(period, start, end, tz)
    except ValueError as exc:
        raise _bad(str(exc)) from exc
    if kind is not None and kind not in activity.KINDS:
        raise _bad(f"The kind is one of {', '.join(activity.KINDS)}")
    space = await space_of(db, current_user)
    if kind == "access" and not activity.sees_access(space):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ORG_ADMIN_REQUIRED", "message": "Only the organization's owner and admins see keys and access"})
    if space.org_id is None:
        actor_id = None   # your own space: only you
    items, nxt = await activity.lines(db, space, w, kind=kind, agent_id=agent_id, actor_id=actor_id,
                                      cursor=decode_cursor(cursor) if cursor else None, limit=limit)
    data = {
        "items": items,
        "next_cursor": encode_cursor(*nxt) if nxt else None,
        "window": {"start": w.first.isoformat(), "end": w.last.isoformat(), "tz": w.tz},
        "space": {"org_id": space.org_id, "org_name": space.org_name, "sees_access": activity.sees_access(space),
                  "everyone": space.everyone},
    }
    if not cursor:
        data["days"] = await activity.run_days(db, space, w, agent_id=agent_id, actor_id=actor_id)
        data["summary"] = {
            **await activity.summary(db, space, w, agent_id=agent_id, actor_id=actor_id),
            "attention": await activity.attention(db, space, w, agent_id=agent_id),
        }
    return {"status": "success", "data": data}
