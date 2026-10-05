import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import (
    api_key_create_rate_limit,
    platform_key_stats_rate_limit,
    webhook_create_rate_limit,
    webhook_delete_rate_limit,
)
from app.models.platform_api_key import PlatformApiKey
from app.models.platform_key_webhook import PlatformKeyWebhook
from app.models.user import User
from app.schemas.platform_key import (
    PlatformKeyCreate,
    PlatformKeyOut,
    PlatformKeyStatsOut,
    PlatformKeyWebhookCreate,
    PlatformKeyWebhookCreated,
    PlatformKeyWebhookOut,
)
from app.schemas.responses import (
    PlatformKeyCreatedResponse,
    PlatformKeyListResponse,
    PlatformKeyStatsResponse,
    PlatformKeyWebhookCreatedResponse,
    PlatformKeyWebhookListResponse,
)
from app.tools._ssrf import check_ssrf
from app.utils.security import hash_token

logger = logging.getLogger(__name__)

router = APIRouter()

MAX_KEYS_PER_USER = 10


async def _owned_agent_ids(db: AsyncSession, user: User, agent_ids: list[str] | None) -> list[str] | None:
    """A key may only be limited to agents the user owns."""
    if agent_ids is None:
        return None
    from app.models.agent import Agent
    wanted = list(dict.fromkeys(agent_ids))
    found = set((await db.execute(
        select(Agent.id).where(Agent.id.in_(wanted), Agent.user_id == user.id, Agent.is_active.is_(True))
    )).scalars().all())
    missing = [a for a in wanted if a not in found]
    if missing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail={"code": "AGENT_NOT_FOUND", "message": f"Agent(s) not found: {', '.join(missing)}"})
    return wanted


@router.get("", summary="List platform API keys", response_model=PlatformKeyListResponse)
async def list_platform_keys(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(PlatformApiKey)
        .where(PlatformApiKey.user_id == current_user.id, PlatformApiKey.is_active == True)  # noqa: E712
        .order_by(PlatformApiKey.created_at.desc())
        .limit(50)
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
    _: None = Depends(api_key_create_rate_limit),
) -> dict:
    if current_user.tier == "free":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This feature requires a Pro or Business plan.",
        )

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
        agent_ids=await _owned_agent_ids(db, current_user, body.agent_ids),
    )
    db.add(key)
    await db.commit()
    await db.refresh(key)

    logger.info("Platform API key created: user=%s key_prefix=%s", current_user.id, prefix)

    out = PlatformKeyOut.model_validate(key).model_dump()
    out["plain_key"] = plain_key
    return {"status": "success", "data": out}


@router.get("/{key_id}/stats", summary="Get usage stats for a platform API key", response_model=PlatformKeyStatsResponse)
async def get_platform_key_stats(
    key_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(platform_key_stats_rate_limit),
) -> dict:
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

    return {
        "status": "success",
        "data": PlatformKeyStatsOut(
            key_id=key.id,
            name=key.name,
            request_count=key.request_count,
            error_count=key.error_count,
            last_used_at=key.last_used_at,
            created_at=key.created_at,
        ).model_dump(),
    }


@router.post("/{key_id}/rotate", summary="Rotate a platform API key", response_model=PlatformKeyCreatedResponse)
async def rotate_platform_key(
    key_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(api_key_create_rate_limit),
) -> dict:
    result = await db.execute(
        select(PlatformApiKey).where(
            PlatformApiKey.id == key_id,
            PlatformApiKey.user_id == current_user.id,
            PlatformApiKey.is_active == True,  # noqa: E712
        )
    )
    old_key = result.scalar_one_or_none()
    if not old_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "KEY_NOT_FOUND", "message": "API key not found"},
        )

    # Revoke old key
    old_key.is_active = False

    # Generate new key preserving name, scopes, expiration
    raw = secrets.token_urlsafe(30)
    plain_key = f"af_live_{raw}"
    hashed = hash_token(plain_key)
    prefix = plain_key[:12]

    new_key = PlatformApiKey(
        user_id=current_user.id,
        name=old_key.name,
        key_prefix=prefix,
        hashed_key=hashed,
        scopes=old_key.scopes,
        expires_at=old_key.expires_at,
        agent_ids=old_key.agent_ids,
    )
    db.add(new_key)
    await db.commit()
    await db.refresh(new_key)

    logger.info("Platform API key rotated: user=%s old=%s new_prefix=%s", current_user.id, key_id, prefix)

    out = PlatformKeyOut.model_validate(new_key).model_dump()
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


# ── Webhooks ─────────────────────────────────────────────────

MAX_WEBHOOKS_PER_KEY = 3


async def _get_owned_active_key(key_id: str, user_id: str, db: AsyncSession) -> PlatformApiKey:
    result = await db.execute(
        select(PlatformApiKey).where(
            PlatformApiKey.id == key_id,
            PlatformApiKey.user_id == user_id,
            PlatformApiKey.is_active == True,  # noqa: E712
        )
    )
    key = result.scalar_one_or_none()
    if not key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "KEY_NOT_FOUND", "message": "API key not found"},
        )
    return key


@router.get("/{key_id}/webhooks", summary="List webhooks for a platform API key", response_model=PlatformKeyWebhookListResponse)
async def list_key_webhooks(
    key_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_owned_active_key(key_id, current_user.id, db)

    result = await db.execute(
        select(PlatformKeyWebhook)
        .where(PlatformKeyWebhook.api_key_id == key_id, PlatformKeyWebhook.is_active == True)  # noqa: E712
        .order_by(PlatformKeyWebhook.created_at.desc())
        .limit(50)
    )
    webhooks = result.scalars().all()
    return {
        "status": "success",
        "data": [PlatformKeyWebhookOut.model_validate(w).model_dump() for w in webhooks],
    }


@router.post("/{key_id}/webhooks", status_code=status.HTTP_201_CREATED, summary="Create a webhook for a platform API key", response_model=PlatformKeyWebhookCreatedResponse)
async def create_key_webhook(
    key_id: str,
    body: PlatformKeyWebhookCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(webhook_create_rate_limit),
) -> dict:
    if current_user.tier == "free":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This feature requires a Pro or Business plan.",
        )

    await _get_owned_active_key(key_id, current_user.id, db)

    # Enforce per-key limit
    count_result = await db.execute(
        select(func.count()).select_from(PlatformKeyWebhook).where(
            PlatformKeyWebhook.api_key_id == key_id,
            PlatformKeyWebhook.is_active == True,  # noqa: E712
        )
    )
    if (count_result.scalar() or 0) >= MAX_WEBHOOKS_PER_KEY:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "WEBHOOK_LIMIT_REACHED", "message": f"Maximum {MAX_WEBHOOKS_PER_KEY} webhooks per key"},
        )

    # SSRF check
    await check_ssrf(body.url)

    from app.utils.crypto import encrypt_api_key

    webhook_secret = secrets.token_hex(32)
    webhook = PlatformKeyWebhook(
        user_id=current_user.id,
        api_key_id=key_id,
        url=body.url,
        events=body.events,
        secret_encrypted=encrypt_api_key(webhook_secret),
    )
    db.add(webhook)
    await db.commit()
    await db.refresh(webhook)

    logger.info("Platform key webhook created: user=%s key=%s url=%s", current_user.id, key_id, body.url)

    out = PlatformKeyWebhookOut.model_validate(webhook).model_dump()
    out["secret"] = webhook_secret  # Show secret once on creation
    return {"status": "success", "data": PlatformKeyWebhookCreated(**out).model_dump()}


@router.delete(
    "/{key_id}/webhooks/{webhook_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a webhook",
)
async def delete_key_webhook(
    key_id: str,
    webhook_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(webhook_delete_rate_limit),
) -> None:
    result = await db.execute(
        select(PlatformKeyWebhook).where(
            PlatformKeyWebhook.id == webhook_id,
            PlatformKeyWebhook.api_key_id == key_id,
            PlatformKeyWebhook.user_id == current_user.id,
        )
    )
    webhook = result.scalar_one_or_none()
    if not webhook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WEBHOOK_NOT_FOUND", "message": "Webhook not found"},
        )

    await db.delete(webhook)
    await db.commit()
