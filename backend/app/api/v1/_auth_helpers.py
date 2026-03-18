"""Shared authentication helpers used by auth and two_factor routers."""

import logging

from fastapi import HTTPException, Response, status

from app.config import get_settings
from app.core.redis_client import store_2fa_session, store_refresh_token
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


async def issue_tokens(user: User, response: Response) -> dict:
    access_token = create_access_token(user.id, user.email)
    refresh_token = create_refresh_token(user.id)
    await store_refresh_token(user.id, refresh_token)
    set_refresh_cookie(response, refresh_token)
    return {
        "status": "success",
        "data": TokenData(access_token=access_token).model_dump(),
    }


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
