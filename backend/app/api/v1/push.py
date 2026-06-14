"""Web Push (browser push) subscription management.

The VAPID public key is exposed to clients; the private key never leaves the
server. Subscription endpoints are validated against an allowlist of known push
services to prevent SSRF when the worker later POSTs to them.
"""
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit
from app.models.push_subscription import PushSubscription
from app.models.user import User
from app.schemas.push import PushSubscribeRequest, PushUnsubscribeRequest

router = APIRouter()

# Browsers route Web Push through a fixed set of vendor services. Restricting
# stored endpoints to these hosts (over https) stops a malicious authenticated
# client from registering an internal/metadata URL that the worker would then
# POST to (SSRF). Entries starting with "." match by suffix (any subdomain).
_ALLOWED_PUSH_HOSTS: tuple[str, ...] = (
    "fcm.googleapis.com",            # Chrome, Edge, Brave, Opera (FCM)
    ".push.services.mozilla.com",    # Firefox
    ".push.apple.com",               # Safari / Apple
    ".notify.windows.com",           # Edge legacy (WNS)
    ".push.microsoft.com",           # Edge (newer)
)


def _is_allowed_push_endpoint(endpoint: str) -> bool:
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    for allowed in _ALLOWED_PUSH_HOSTS:
        if allowed.startswith("."):
            if host == allowed[1:] or host.endswith(allowed):
                return True
        elif host == allowed:
            return True
    return False


@router.get("/vapid-public-key", summary="Get the VAPID public key for Web Push")
async def vapid_public_key(
    _current_user: User = Depends(get_current_user),
) -> dict:
    # Public key is safe to expose; empty string signals the feature is disabled.
    # Auth-gated only for consistency with the rest of the API.
    return {"status": "success", "data": {"key": get_settings().VAPID_PUBLIC_KEY}}


@router.post("/subscribe", summary="Register a Web Push subscription")
async def subscribe(
    body: PushSubscribeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not get_settings().VAPID_PRIVATE_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "PUSH_DISABLED", "message": "Web Push is not configured"},
        )

    await check_rate_limit(f"rl:push:sub:{current_user.id}", limit=30, window_seconds=60)

    if not _is_allowed_push_endpoint(body.endpoint):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_ENDPOINT", "message": "Unsupported push endpoint"},
        )

    # Upsert by endpoint: re-subscribing the same browser refreshes its keys and
    # reassigns ownership to the current user (endpoints are globally unique).
    existing = (await db.execute(
        select(PushSubscription).where(PushSubscription.endpoint == body.endpoint)
    )).scalar_one_or_none()

    if existing:
        existing.user_id = current_user.id
        existing.p256dh = body.keys.p256dh
        existing.auth = body.keys.auth
    else:
        db.add(PushSubscription(
            user_id=current_user.id,
            endpoint=body.endpoint,
            p256dh=body.keys.p256dh,
            auth=body.keys.auth,
        ))

    await db.commit()
    return {"status": "success", "message": "Subscribed"}


@router.delete("/subscribe", summary="Remove a Web Push subscription")
async def unsubscribe(
    body: PushUnsubscribeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Scope the delete to the caller so one user can't drop another's subscription.
    await db.execute(
        delete(PushSubscription).where(
            PushSubscription.endpoint == body.endpoint,
            PushSubscription.user_id == current_user.id,
        )
    )
    await db.commit()
    return {"status": "success", "message": "Unsubscribed"}
