import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.platform_api_key import PlatformApiKey
from app.models.user import User
from app.schemas.platform_key import PlatformKeyCreate, PlatformKeyOut
from app.schemas.responses import PlatformKeyCreatedResponse, PlatformKeyListResponse
from app.utils.security import hash_token

logger = logging.getLogger(__name__)

router = APIRouter()

MAX_KEYS_PER_USER = 10


@router.get("", summary="List platform API keys", response_model=PlatformKeyListResponse)
async def list_platform_keys(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(PlatformApiKey)
        .where(PlatformApiKey.user_id == current_user.id, PlatformApiKey.is_active == True)  # noqa: E712
        .order_by(PlatformApiKey.created_at.desc())
    )
    keys = result.scalars().all()
    return {
        "status": "success",
        "data": [PlatformKeyOut.model_validate(k).model_dump() for k in keys],
    }


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a platform API key", response_model=PlatformKeyCreatedResponse)
async def create_platform_key(
    body: PlatformKeyCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Enforce per-user limit
    count_result = await db.execute(
        select(func.count()).select_from(PlatformApiKey).where(
            PlatformApiKey.user_id == current_user.id,
            PlatformApiKey.is_active == True,  # noqa: E712
        )
    )
    if (count_result.scalar() or 0) >= MAX_KEYS_PER_USER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "KEY_LIMIT_REACHED", "message": f"Maximum {MAX_KEYS_PER_USER} active API keys allowed"},
        )

    # Generate key
    raw = secrets.token_urlsafe(30)
    plain_key = f"af_live_{raw}"
    hashed = hash_token(plain_key)
    prefix = plain_key[:12]

    expires_at = None
    if body.expires_in_days:
        expires_at = datetime.now(timezone.utc) + timedelta(days=body.expires_in_days)

    key = PlatformApiKey(
        user_id=current_user.id,
        name=body.name,
        key_prefix=prefix,
        hashed_key=hashed,
        scopes=body.scopes,
        expires_at=expires_at,
    )
    db.add(key)
    await db.commit()
    await db.refresh(key)

    logger.info("Platform API key created: user=%s key_prefix=%s", current_user.id, prefix)

    out = PlatformKeyOut.model_validate(key).model_dump()
    out["plain_key"] = plain_key
    return {"status": "success", "data": out}


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke a platform API key")
async def delete_platform_key(
    key_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(PlatformApiKey).where(
            PlatformApiKey.id == key_id,
            PlatformApiKey.user_id == current_user.id,
        )
    )
    key = result.scalar_one_or_none()
    if not key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "KEY_NOT_FOUND", "message": "API key not found"},
        )

    logger.info("Platform API key deleted: user=%s key_id=%s", current_user.id, key_id)
    await db.delete(key)
    await db.commit()
