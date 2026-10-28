import uuid
"""Shared authentication helpers used by auth and two_factor routers."""

import logging

from fastapi import HTTPException, Request, Response, status

from app.config import get_settings
from app.core.redis_client import grace_successor, rotate_refresh_token, store_2fa_session, store_refresh_token
from app.models.user import User
from app.schemas.auth import TokenData, TwoFactorChallengeData
from app.utils.security import (
    create_2fa_session_token,
    create_access_token,
    create_refresh_token,
    verify_password,
)

logger = logging.getLogger(__name__)
settings = get_settings()


def set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key="refresh_token",
        value=token,
        httponly=True,
        secure=settings.APP_ENV == "production",
        samesite="strict",
        max_age=settings.JWT_REFRESH_TOKEN_EXPIRES,
        path="/api/v1/auth/refresh",
    )


def session_of(request: Request) -> str | None:
    """The login session (sid) of the request's access token, if any."""
    from app.utils.security import decode_token
    auth = request.headers.get("authorization") or ""
    if not auth.lower().startswith("bearer "):
        return None
    try:
        return decode_token(auth[7:]).get("sid")
    except HTTPException:
        return None


def device_of(request: Request) -> dict[str, str]:
    """Where a new session signs in from: its user agent, address and time."""
    from datetime import datetime, timezone
    from app.core.rate_limit import client_ip
    return {"ua": (request.headers.get("user-agent") or "")[:300], "ip": client_ip(request) or "",
            "at": str(int(datetime.now(timezone.utc).timestamp()))}


async def issue_tokens(user: User, response: Response, request: Request, sid: str | None = None) -> dict:
    """A new login session (sid=None) or the next tokens of session *sid* (refresh)."""
    device = None if sid else device_of(request)
    sid = sid or uuid.uuid4().hex
    access_token = create_access_token(user.id, user.email, sid=sid)
    refresh_token = create_refresh_token(user.id, sid=sid)
    await store_refresh_token(user.id, refresh_token, sid, device)
    set_refresh_cookie(response, refresh_token)
    return {
        "status": "success",
        "data": TokenData(access_token=access_token).model_dump(),
    }


async def refresh_tokens(user: User, response: Response, sid: str, presented: str, *, rotate: bool) -> dict:
    """The next tokens of session *sid*. rotate=False: the presented token is
    the previous one, within its grace period (another tab rotated a moment
    ago, or this browser never received the new cookie) — it gets the same
    new refresh token that rotation issued, not another one. A lost rotation
    race is treated the same way."""
    access_token = create_access_token(user.id, user.email, sid=sid)
    refresh_token = None
    if rotate:
        candidate = create_refresh_token(user.id, sid=sid)
        if await rotate_refresh_token(user.id, sid, presented, candidate):
            refresh_token = candidate
    if refresh_token is None:
        refresh_token = await grace_successor(user.id, sid)
    if refresh_token:
        set_refresh_cookie(response, refresh_token)
    return {"status": "success", "data": TokenData(access_token=access_token).model_dump()}


async def issue_2fa_challenge(user: User, provider: str | None = None) -> dict:
    """Create a 2FA session and return a challenge response."""
    session_token = create_2fa_session_token(user.id)
    await store_2fa_session(user.id, session_token)
    source = f"provider={provider} " if provider else ""
    logger.info("2fa_challenge %suser=%s", source, user.id)
    return {
        "status": "success",
        "data": TwoFactorChallengeData(session_token=session_token).model_dump(),
    }


def require_password(user: User, password: str) -> None:
    """Verify user has a password and it matches, or raise 403."""
    if not user.password_hash or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "INVALID_PASSWORD", "message": "Incorrect password"},
        )
