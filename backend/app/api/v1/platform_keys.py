import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent_access import Access, accessible_agents, org_role
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import (
    api_key_create_rate_limit,
    platform_key_stats_rate_limit,
)
from app.models.organization import Organization
from app.models.platform_api_key import PlatformApiKey
from app.models.user import User
from app.schemas.platform_key import (
    PlatformKeyCreate,
    PlatformKeyOut,
    PlatformKeyStatsOut,
)
from app.schemas.responses import (
    PlatformKeyCreatedResponse,
    PlatformKeyListResponse,
    PlatformKeyStatsResponse,
)
from app.utils.security import hash_token

logger = logging.getLogger(__name__)

router = APIRouter()

MAX_KEYS_PER_USER = 10


async def _owned_agent_ids(db: AsyncSession, user: User, agent_ids: list[str] | None,
                           org_id: str | None) -> list[str] | None:
    """A key may only be limited to agents the user may use, of its space."""
    if agent_ids is None:
        return None
    from app.models.agent import Agent
    wanted = list(dict.fromkeys(agent_ids))
    space = Agent.org_id.is_(None) if org_id is None else Agent.org_id == org_id
    found = set((await db.execute(
        select(Agent.id).where(Agent.id.in_(wanted), space, accessible_agents(user.id, Access.USE),
                               Agent.is_active.is_(True))
    )).scalars().all())
    missing = [a for a in wanted if a not in found]
    if missing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail={"code": "AGENT_NOT_FOUND", "message": f"Agent(s) not found: {', '.join(missing)}"})
    return wanted


async def _org_names(db: AsyncSession, org_ids: set[str]) -> dict[str, str]:
    if not org_ids:
        return {}
    return dict((await db.execute(select(Organization.id, Organization.name).where(Organization.id.in_(org_ids)))).all())



async def _note(db: AsyncSession, key: PlatformApiKey, user_id: str, event: str, summary: str,
                request: Request) -> None:
    """A platform API key made, replaced or revoked, on the Activity page of
    its space — its name and first characters, never the key — and in your
    security log (Settings › Audit log)."""
    from app.utils.activity import record_activity
    from app.utils.audit import record_audit
    await record_audit(db, user_id, "platform_key." + event.split(".", 1)[1], request,
                       details=f"{key.name} ({key.key_prefix}…)")
    await record_activity(db, org_id=key.org_id, actor_id=user_id, event_type=event, target_type="api_key",
                          target_id=key.id, target_name=key.name, summary=summary,
                          metadata={"prefix": key.key_prefix, "scopes": list(key.scopes or [])})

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
    names = await _org_names(db, {k.org_id for k in keys if k.org_id})
    return {
        "status": "success",
        "data": [{**PlatformKeyOut.model_validate(k).model_dump(), "org_name": names.get(k.org_id)} for k in keys],
    }


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a platform API key", response_model=PlatformKeyCreatedResponse)
async def create_platform_key(
    body: PlatformKeyCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(api_key_create_rate_limit),
) -> dict:
    # A key of an organization: you are in it, and it goes by its plan.
    tier = current_user.tier
    if body.org_id:
        if await org_role(db, current_user.id, body.org_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "ORG_NOT_FOUND", "message": "Organization not found"})
        tier = (await db.execute(select(Organization.tier).where(Organization.id == body.org_id))).scalar_one()
    if tier == "free":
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
        agent_ids=await _owned_agent_ids(db, current_user, body.agent_ids, body.org_id),
        org_id=body.org_id,
    )
    db.add(key)
    await db.flush()
    await _note(db, key, current_user.id, "api_key.created", f"made API key {key.name}", request)
    await db.commit()
    await db.refresh(key)

    logger.info("Platform API key created: user=%s key_prefix=%s org=%s", current_user.id, prefix, body.org_id)

    out = PlatformKeyOut.model_validate(key).model_dump()
    out["org_name"] = (await _org_names(db, {key.org_id})).get(key.org_id) if key.org_id else None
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
    request: Request,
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
        org_id=old_key.org_id,
    )
    db.add(new_key)
    await db.flush()
    await _note(db, new_key, current_user.id, "api_key.rotated", f"replaced API key {new_key.name} with a new one", request)
    await db.commit()
    await db.refresh(new_key)

    logger.info("Platform API key rotated: user=%s old=%s new_prefix=%s", current_user.id, key_id, prefix)

    out = PlatformKeyOut.model_validate(new_key).model_dump()
    out["org_name"] = (await _org_names(db, {new_key.org_id})).get(new_key.org_id) if new_key.org_id else None
    out["plain_key"] = plain_key
    return {"status": "success", "data": out}


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke a platform API key")
async def delete_platform_key(
    key_id: str,
    request: Request,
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
    await _note(db, key, current_user.id, "api_key.revoked", f"revoked API key {key.name}", request)
    await db.delete(key)
    await db.commit()
