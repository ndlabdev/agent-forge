import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import api_key_create_rate_limit
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.schemas.api_key import ApiKeyCreate, ApiKeyOut
from app.schemas.responses import ApiKeyListResponse, ApiKeyResponse, MessageResponse
from app.utils.crypto import encrypt_api_key

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("", summary="List all API keys", response_model=ApiKeyListResponse)
async def list_api_keys(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(UserApiKey)
        .where(UserApiKey.user_id == current_user.id)
        .order_by(UserApiKey.created_at.desc())
        .limit(50)
    )
    keys = result.scalars().all()

    return {
        "status": "success",
        "data": [ApiKeyOut.model_validate(k).model_dump() for k in keys],
    }


@router.post("", status_code=status.HTTP_201_CREATED, summary="Add a new API key (BYOK)", response_model=ApiKeyResponse)
async def create_api_key(
    body: ApiKeyCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(api_key_create_rate_limit),
) -> dict:
    key_hint = f"...{body.api_key[-4:]}"

    api_key = UserApiKey(
        user_id=current_user.id,
        provider=body.provider,
        encrypted_key=encrypt_api_key(body.api_key),
        key_hint=key_hint,
    )
    db.add(api_key)

    from app.utils.audit import record_audit
    await record_audit(db, current_user.id, "api_key_created", request, details=f"provider={body.provider}")
    from app.utils.activity import record_activity
    await record_activity(db, org_id=None, actor_id=current_user.id, event_type="provider_key.added",
                          target_type="provider_key", target_name=body.provider,
                          summary=f"added your own {body.provider} key")

    await db.commit()
    await db.refresh(api_key)
    logger.info("api_key_created user=%s provider=%s", current_user.id, body.provider)

    return {
        "status": "success",
        "data": ApiKeyOut.model_validate(api_key).model_dump(),
    }


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an API key")
async def delete_api_key(
    key_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(UserApiKey).where(UserApiKey.id == key_id, UserApiKey.user_id == current_user.id)
    )
    api_key = result.scalar_one_or_none()

    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "API_KEY_NOT_FOUND", "message": "API key not found"},
        )

    provider = api_key.provider
    await db.delete(api_key)

    from app.utils.audit import record_audit
    await record_audit(db, current_user.id, "api_key_revoked", request, details=f"provider={provider}")
    from app.utils.activity import record_activity
    await record_activity(db, org_id=None, actor_id=current_user.id, event_type="provider_key.removed",
                          target_type="provider_key", target_name=provider,
                          summary=f"removed your own {provider} key")

    await db.commit()
    logger.info("api_key_deleted user=%s key=%s provider=%s", current_user.id, key_id, provider)


@router.patch("/{key_id}/toggle", summary="Toggle API key active status", response_model=ApiKeyResponse)
async def toggle_api_key(
    key_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(UserApiKey).where(UserApiKey.id == key_id, UserApiKey.user_id == current_user.id)
    )
    api_key = result.scalar_one_or_none()

    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "API_KEY_NOT_FOUND", "message": "API key not found"},
        )

    api_key.is_active = not api_key.is_active
    await db.commit()
    await db.refresh(api_key)

    return {
        "status": "success",
        "data": ApiKeyOut.model_validate(api_key).model_dump(),
    }
