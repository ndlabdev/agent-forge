import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import secret_create_rate_limit
from app.models.user import User
from app.models.secret import Secret
from app.schemas.secret import SecretCreate, SecretUpdate, SecretOut
from app.schemas.responses import SecretResponse, SecretListResponse
from app.utils.crypto import encrypt_api_key

logger = logging.getLogger(__name__)
router = APIRouter()

SECRETS_LIMIT = 50


def _visibility_filter(user: User) -> or_:
    """Secrets visible: own secrets + org secrets if user has active org."""
    conditions = [Secret.user_id == user.id]
    if user.active_org_id:
        conditions.append(Secret.org_id == user.active_org_id)
    return or_(*conditions)


async def _get_secret_or_404(secret_id: str, user: User, db: AsyncSession) -> Secret:
    result = await db.execute(
        select(Secret).where(Secret.id == secret_id, _visibility_filter(user))
    )
    secret = result.scalar_one_or_none()
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SECRET_NOT_FOUND", "message": "Secret not found"},
        )
    return secret


@router.get("", summary="List secrets", response_model=SecretListResponse)
async def list_secrets(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(Secret)
        .where(_visibility_filter(current_user))
        .order_by(Secret.created_at.desc())
        .limit(SECRETS_LIMIT)
    )
    secrets = result.scalars().all()

    return {
        "status": "success",
        "data": [SecretOut.model_validate(s).model_dump() for s in secrets],
    }


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a secret", response_model=SecretResponse)
async def create_secret(
    body: SecretCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(secret_create_rate_limit),
) -> dict:
    existing = await db.execute(
        select(Secret.id).where(
            Secret.name == body.name,
            _visibility_filter(current_user),
        ).limit(1)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "SECRET_NAME_EXISTS", "message": "A secret with this name already exists"},
        )

    secret = Secret(
        user_id=current_user.id,
        org_id=current_user.active_org_id,
        name=body.name,
        description=body.description,
        encrypted_value=encrypt_api_key(body.value),
        browser_domains=body.browser_domains,
    )
    db.add(secret)
    await db.commit()
    await db.refresh(secret)
    logger.info("secret_created user=%s name=%s org=%s", current_user.id, body.name, current_user.active_org_id)

    return {
        "status": "success",
        "data": SecretOut.model_validate(secret).model_dump(),
    }


@router.patch("/{secret_id}", summary="Update a secret", response_model=SecretResponse)
async def update_secret(
    secret_id: str,
    body: SecretUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    secret = await _get_secret_or_404(secret_id, current_user, db)

    if body.value is not None:
        secret.encrypted_value = encrypt_api_key(body.value)
    if body.description is not None:
        secret.description = body.description
    if "browser_domains" in body.model_fields_set:
        secret.browser_domains = body.browser_domains

    await db.commit()
    await db.refresh(secret)
    logger.info("secret_updated user=%s secret=%s", current_user.id, secret_id)

    return {
        "status": "success",
        "data": SecretOut.model_validate(secret).model_dump(),
    }


@router.delete("/{secret_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a secret")
async def delete_secret(
    secret_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    secret = await _get_secret_or_404(secret_id, current_user, db)
    await db.delete(secret)
    await db.commit()
    logger.info("secret_deleted user=%s secret=%s name=%s", current_user.id, secret_id, secret.name)


@router.patch("/{secret_id}/toggle", summary="Toggle secret active status", response_model=SecretResponse)
async def toggle_secret(
    secret_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    secret = await _get_secret_or_404(secret_id, current_user, db)
    secret.is_active = not secret.is_active
    await db.commit()
    await db.refresh(secret)

    return {
        "status": "success",
        "data": SecretOut.model_validate(secret).model_dump(),
    }
