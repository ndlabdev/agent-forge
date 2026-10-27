from secrets import token_hex

from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import AsyncSessionFactory, get_db
from app.core.logging_config import request_id_var
from app.models.notification import Notification
from app.models.user import User
from app.core import notify
from app.schemas.responses import UnreadCountResponse
from app.utils.pagination import encode_cursor, decode_cursor
from app.utils.query_helpers import escape_like

router = APIRouter()

# Per-user notification stream stays open far longer than a single run; the
# client auto-reconnects, so an hour-long ceiling just bounds idle sockets.
_NOTIFICATION_WS_TIMEOUT = 3600


class _Ids(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)


class _Mute(BaseModel):
    kind: str = Field(min_length=1, max_length=50)
    muted: bool


def _zone(tz: str) -> str:
    try:
        ZoneInfo(tz)
    except Exception:
        raise HTTPException(422, {"code": "BAD_TIMEZONE", "message": "Unknown time zone"})
    return tz


def _shown(user: User) -> list:
    """What the person sees: theirs, less the kinds they turned off."""
    where = [Notification.user_id == user.id]
    mutes = [m for m in (user.notification_mutes or []) if isinstance(m, str)]
    if mutes:
        where.append(Notification.event.not_in(mutes))
    return where


def _in_group(group: str | None) -> list:
    if not group:
        return []
    if group not in notify.GROUPS:
        raise HTTPException(422, {"code": "BAD_GROUP", "message": f"Group is one of {', '.join(notify.GROUPS)}"})
    events = notify.events_in(group)
    if group == "updates":  # kinds not in the catalogue are shown as updates
        return [or_(Notification.event.in_(events), Notification.event.not_in(list(notify.KINDS)))]
    return [Notification.event.in_(events)]


async def _group_counts(db: AsyncSession, user: User) -> dict:
    rows = (await db.execute(
        select(Notification.event, func.count(), func.count(case((Notification.is_read.is_(False), 1))))
        .where(*_shown(user)).group_by(Notification.event))).all()
    out = {g: {"total": 0, "unread": 0} for g in notify.GROUPS}
    for event, total, unread in rows:
        g = notify.kind_of(event).group
        out[g]["total"] += total
        out[g]["unread"] += unread
    return out


@router.get("", summary="List notifications for the current user")
async def list_notifications(
    cursor: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
    unread_only: bool = Query(default=False),
    group: str | None = Query(default=None, max_length=20, description="needs | runs | updates | account"),
    kind: str | None = Query(default=None, max_length=50),
    agent_id: str | None = Query(default=None, max_length=64),
    q: str | None = Query(default=None, max_length=100, description="Words in the title or body"),
    tz: str = Query(default="UTC", max_length=64, description="The viewer's time zone: what a day is"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Notifications, newest first, repeats put together (docs/NOTIFICATIONS_PLAN.md
    N4): the same kind, about the same agent (or with the same title), on the
    same day in *tz* — one item, with how many, how many unread, and their ids.
    The kinds you turned off aren't listed or counted."""
    zone = _zone(tz)
    where = [*_shown(current_user), *_in_group(group)]
    if unread_only:
        where.append(Notification.is_read.is_(False))
    if kind:
        where.append(Notification.event == kind)
    if agent_id:
        where.append(Notification.agent_id == agent_id)
    if q and q.strip():
        like = f"%{escape_like(q.strip())}%"
        where.append(or_(Notification.title.ilike(like, escape="\\"), Notification.body.ilike(like, escape="\\")))

    day = func.date(func.timezone(zone, Notification.created_at)).label("day")
    who = func.coalesce(Notification.agent_id, Notification.title).label("who")
    order = (Notification.created_at.desc(), Notification.id.desc())
    grouped = (
        select(Notification.event, who, day,
               func.count().label("n"),
               func.count(case((Notification.is_read.is_(False), 1))).label("unread"),
               func.max(Notification.created_at).label("latest"),
               func.min(Notification.created_at).label("first"),
               func.array_agg(aggregate_order_by(Notification.id, *order)).label("ids"))
        .where(*where).group_by(Notification.event, who, day)
    ).subquery()
    latest_id = grouped.c.ids[1]
    query = select(grouped, latest_id.label("latest_id")).order_by(grouped.c.latest.desc(), latest_id.desc()).limit(limit + 1)
    if cursor:
        ts, cid = decode_cursor(cursor)
        query = query.where(or_(grouped.c.latest < ts, and_(grouped.c.latest == ts, latest_id < cid)))
    rows = (await db.execute(query)).all()
    more = len(rows) > limit
    rows = rows[:limit]
    latest = {n.id: n for n in (await db.execute(
        select(Notification).where(Notification.id.in_([r.latest_id for r in rows])))).scalars()} if rows else {}
    items = [{**notify.out(latest[r.latest_id]), "count": r.n, "unread": r.unread, "ids": list(r.ids)[:100],
              "first_at": r.first, "day": r.day.isoformat()} for r in rows if r.latest_id in latest]
    next_cursor = encode_cursor(rows[-1].latest, rows[-1].latest_id) if more and rows else None
    groups = await _group_counts(db, current_user)
    return {"status": "success", "data": items, "meta": {
        "next_cursor": next_cursor, "groups": groups,
        "total": sum(g["total"] for g in groups.values()), "unread": sum(g["unread"] for g in groups.values()),
    }}


@router.get("/unread-count", summary="Get unread notification count", response_model=UnreadCountResponse)
async def unread_count(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Unread, less the kinds you turned off — and how many of them need you."""
    rows = (await db.execute(
        select(Notification.event, func.count()).where(*_shown(current_user), Notification.is_read.is_(False))
        .group_by(Notification.event))).all()
    needs = sum(n for e, n in rows if notify.kind_of(e).group == "needs")
    return {"status": "success", "data": {"count": sum(n for _, n in rows), "needs": needs}}


@router.get("/kinds", summary="The kinds of notification, and those you turned off")
async def list_kinds(current_user: User = Depends(get_current_user)) -> dict:
    return {"status": "success", "data": {
        "groups": [{"id": g, "label": label} for g, label in notify.GROUPS.items()],
        "kinds": [{"event": e, "group": k.group, "label": k.label, "icon": k.icon, "tone": k.tone}
                  for e, k in notify.KINDS.items()],
        "muted": list(current_user.notification_mutes or []),
    }}


@router.put("/mutes", summary="Turn a kind of notification off or on in the app")
async def set_mute(
    body: _Mute,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Off: it's still made (and still emailed or pushed where those are on),
    never listed or counted here."""
    if body.kind not in notify.KINDS:
        raise HTTPException(422, {"code": "UNKNOWN_KIND", "message": "Unknown kind of notification"})
    user = (await db.execute(select(User).where(User.id == current_user.id).with_for_update())).scalar_one()
    mutes = [m for m in (user.notification_mutes or []) if m != body.kind]
    if body.muted:
        mutes.append(body.kind)
    user.notification_mutes = sorted(mutes)
    await db.commit()
    current_user.notification_mutes = user.notification_mutes  # this request's copy, too
    return {"status": "success", "data": {"muted": user.notification_mutes}}


# Static routes MUST come before dynamic /{notification_id} routes
@router.patch("/read-all", summary="Mark all notifications as read")
async def mark_all_read(
    group: str | None = Query(default=None, max_length=20),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """All of them, or all of one group."""
    await db.execute(update(Notification).where(
        Notification.user_id == current_user.id, Notification.is_read.is_(False), *_in_group(group))
        .values(is_read=True))
    await db.commit()
    return {"status": "success", "message": "Marked as read"}


@router.patch("/read", summary="Mark some notifications as read")
async def mark_some_read(
    body: _Ids,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """These (a grouped item's ids) — yours only."""
    await db.execute(update(Notification).where(
        Notification.user_id == current_user.id, Notification.id.in_(body.ids), Notification.is_read.is_(False))
        .values(is_read=True))
    await db.commit()
    return {"status": "success", "message": "Marked as read"}


@router.delete("/read", summary="Delete the notifications already read", status_code=200)
async def delete_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    gone = (await db.execute(delete(Notification).where(
        Notification.user_id == current_user.id, Notification.is_read.is_(True)))).rowcount or 0
    await db.commit()
    return {"status": "success", "data": {"deleted": gone}}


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


@router.websocket("/ws")
async def notifications_ws(
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    """Per-user real-time notification stream.

    Subscribes the client to its own ``user:{user_id}`` Redis Pub/Sub channel.
    The worker publishes a ``notification`` event here right after persisting an
    in-app notification (run completed / failed / timed out), so the bell updates
    instantly instead of waiting for the 30s poll. Long-lived: stays open until
    the client disconnects or the idle timeout elapses.
    """
    # Reuse the run WebSocket auth/forward helpers (token extraction, JWT decode,
    # origin + revocation checks, rate limit). Imported lazily to avoid a circular
    # import at module load (runs.py imports from several siblings).
    from app.api.v1.runs import (
        _extract_ws_token,
        _ws_authenticate,
        _ws_subscribe_and_forward,
    )

    request_id_var.set(f"ws-{token_hex(6)}")
    extracted = _extract_ws_token(websocket, token)
    if not extracted:
        await websocket.close(code=4401)
        return
    user_id = await _ws_authenticate(websocket, extracted)
    if not user_id:
        return

    async with AsyncSessionFactory() as db:
        is_active = (await db.execute(
            select(User.is_active).where(User.id == user_id)
        )).scalar_one_or_none()
        if not is_active:
            await websocket.close(code=4401)
            return

    await _ws_subscribe_and_forward(
        websocket, f"user:{user_id}", _NOTIFICATION_WS_TIMEOUT, close_on_done=False
    )
