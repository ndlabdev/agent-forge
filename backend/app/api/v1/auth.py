from datetime import datetime, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import login_rate_limit, register_rate_limit
from app.api.deps import get_current_user
from app.core.redis_client import revoke_refresh_token, store_refresh_token, verify_refresh_token
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshRequest, RegisterRequest, TokenData
from app.utils.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)

router = APIRouter()
settings = get_settings()


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key="refresh_token",
        value=token,
        httponly=True,
        secure=settings.APP_ENV == "production",
        samesite="strict",
        max_age=settings.JWT_REFRESH_TOKEN_EXPIRES,
        path="/api/v1/auth/refresh",
    )


async def _issue_tokens(user: User, response: Response) -> dict:
    access_token = create_access_token(user.id, user.email)
    refresh_token = create_refresh_token(user.id)
    await store_refresh_token(user.id, refresh_token)
    _set_refresh_cookie(response, refresh_token)
    return {
        "status": "success",
        "data": TokenData(
            access_token=access_token,
            refresh_token=refresh_token,
        ).model_dump(),
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(register_rate_limit),
) -> dict:
    result = await db.execute(select(User).where(User.email == body.email))
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_EXISTS", "message": "Email already registered"},
        )

    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        name=body.name,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    return await _issue_tokens(user, response)


@router.post("/login")
async def login(
    body: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(login_rate_limit),
) -> dict:
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()

    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid email or password"},
        )

    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()

    return await _issue_tokens(user, response)


@router.post("/refresh")
async def refresh(
    response: Response,
    body: RefreshRequest = RefreshRequest(),
    cookie_token: str | None = Cookie(default=None, alias="refresh_token"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    token = cookie_token or body.refresh_token
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "MISSING_TOKEN", "message": "Refresh token required"},
        )

    payload = decode_token(token)

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Invalid token type"},
        )

    user_id: str = payload["sub"]

    if not await verify_refresh_token(user_id, token):
        await revoke_refresh_token(user_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "REFRESH_TOKEN_INVALID", "message": "Refresh token is invalid or has been reused"},
        )

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_NOT_FOUND", "message": "User not found or inactive"},
        )

    return await _issue_tokens(user, response)


@router.post("/logout")
async def logout(
    response: Response,
    current_user: User = Depends(get_current_user),
) -> dict:
    await revoke_refresh_token(str(current_user.id))
    response.delete_cookie(
        key="refresh_token",
        path="/api/v1/auth/refresh",
    )
    return {"status": "success", "data": None}
