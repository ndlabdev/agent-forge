import asyncio
import logging
from collections.abc import Callable, Coroutine
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader, HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, select, update

from app.core import key_scope
from app.core.agent_access import Access, access_to, level_name, org_role
from app.core.database import AsyncSessionFactory, get_db
from app.models.agent import Agent
from app.models.org_member import OrgMember
from app.models.organization import Organization
from app.models.platform_api_key import PlatformApiKey
from app.models.user import User
from app.core.redis_client import is_session_revoked, is_token_blacklisted, is_user_tokens_revoked
from app.utils.security import decode_token, hash_token

logger = logging.getLogger(__name__)
_bearer = HTTPBearer()
_bearer_optional = HTTPBearer(auto_error=False)
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def _authenticate_jwt(credentials: HTTPAuthorizationCredentials, db: AsyncSession) -> User:
    """Shared JWT authentication logic used by both strict and optional auth."""
    payload = decode_token(credentials.credentials)

    if payload.get("type") != "access":
        logger.warning("invalid_token_type")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Invalid token type"},
        )

    # Check JTI blacklist (single-token revocation)
    jti = payload.get("jti")
    if jti and await is_token_blacklisted(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_REVOKED", "message": "Token has been revoked"},
        )

    user_id: str | None = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Token missing subject"},
        )

    # Check user-level revocation (ban/delete invalidates all tokens) and
    # session-level (that login session was logged out / revoked)
    token_iat = payload.get("iat", 0)
    if await is_user_tokens_revoked(user_id, token_iat) or await is_session_revoked(payload.get("sid"), token_iat):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_REVOKED", "message": "Token has been revoked"},
        )

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        logger.warning("auth_user_not_found user=%s", user_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_NOT_FOUND", "message": "User not found or inactive"},
        )

    key_scope.bind(None)  # a web session: no key scope
    return user


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    return await _authenticate_jwt(credentials, db)


async def get_single_step_agent(agent_id: str, user_id: str, db: AsyncSession, user: User | None = None,
                                need: Access = Access.MANAGE) -> Agent:
    """get_owned_agent for what only a single-step agent has — its own prompt,
    model loop, tools, knowledge and memory (evals,
    optimisation, examples, versions…). An agent with steps has none of these
    itself; the agents its steps run do."""
    agent = await get_owned_agent(agent_id, user_id, db, user, need=need)
    if agent.pipeline:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NOT_FOR_MULTI_STEP_AGENT",
                    "message": "This doesn't apply to an agent with steps — use it on the agents its steps run"},
        )
    return agent


_NEEDS = {
    Access.USE: "use it",
    Access.AUTOMATE: "run it unattended (schedules, webhooks, widgets, batches)",
    Access.MANAGE: "change its settings",
}


async def get_owned_agent(agent_id: str, user_id: str, db: AsyncSession, user: User | None = None,
                          need: Access = Access.MANAGE) -> Agent:
    """The agent, if the person has at least *need* on it (core/agent_access).

    *need* defaults to MANAGE: an endpoint that doesn't say what it does gets
    the strictest check. No access at all: 404 (an agent's existence isn't
    told). Some, but less than *need*: 403 ACCESS_REQUIRED, saying what is
    needed and what they have. *user* is accepted for older callers; the
    selected organization plays no part.
    """
    agent = (await db.execute(
        select(Agent).where(Agent.id == agent_id, Agent.is_active.is_(True)))).scalar_one_or_none()
    access = await access_to(db, user_id, agent) if agent is not None else Access.NONE
    if access == Access.NONE:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found"},
        )
    if access < need:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ACCESS_REQUIRED", "need": level_name(need), "have": level_name(access),
                    "message": f"You can {level_name(access)} this agent; to {_NEEDS[need]} you need "
                               f"{level_name(need)} access — ask its organization's owner or an admin."},
        )
    return agent


def selected_org_id(user: User) -> str | None:
    """The organization a request works in: an API key's own (or none, a
    personal key — core/key_scope); in the app, the one selected."""
    scope = key_scope.current()
    return scope.org_id if scope is not None else user.active_org_id


async def get_active_org(user: User, db: AsyncSession) -> tuple[OrgMember, Organization] | None:
    """Return (OrgMember, Organization) for the organization the request works
    in (selected_org_id), or None."""
    scope = key_scope.current()
    if scope is not None:
        if not scope.org_id:
            return None
        row = (await db.execute(
            select(OrgMember, Organization).join(Organization, OrgMember.org_id == Organization.id).where(
                OrgMember.user_id == user.id, OrgMember.org_id == scope.org_id, Organization.is_active.is_(True),
            ))).one_or_none()
        return (row[0], row[1]) if row else None
    if not user.active_org_id:
        return None

    result = await db.execute(
        select(OrgMember, Organization)
        .join(Organization, OrgMember.org_id == Organization.id)
        .where(
            and_(
                OrgMember.user_id == user.id,
                OrgMember.org_id == user.active_org_id,
                Organization.is_active == True,  # noqa: E712
            )
        )
    )
    row = result.one_or_none()
    if not row:
        # active_org_id is stale — clear it
        user.active_org_id = None
        await db.commit()
        return None
    return row[0], row[1]


async def require_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """Dependency — raises 403 if user is not a platform admin."""
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ADMIN_REQUIRED", "message": "Admin access required"},
        )
    return current_user


async def require_org_owner(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> tuple[User, OrgMember, Organization]:
    """Dependency — raises 403 if user is not an org owner of the active org."""
    org_data = await get_active_org(current_user, db)
    if not org_data:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "NOT_IN_ORG", "message": "You are not in an organization"},
        )
    member, org = org_data
    if member.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "NOT_OWNER", "message": "Only the organization owner can perform this action"},
        )
    return current_user, member, org


async def require_org_member(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> tuple[User, OrgMember, Organization]:
    """Dependency — anyone in the active organization (any role)."""
    org_data = await get_active_org(current_user, db)
    if not org_data:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "NOT_IN_ORG", "message": "You are not in an organization"},
        )
    member, org = org_data
    return current_user, member, org


async def require_org_manager(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> tuple[User, OrgMember, Organization]:
    """Dependency — the active organization's owner or an admin (core/permissions)."""
    user, member, org = await require_org_member(current_user, db)
    if member.role not in ("owner", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ROLE_REQUIRED", "need": "admin",
                    "message": "Only the organization's owner or an admin can do this"},
        )
    return user, member, org


# ── Dual Auth: JWT + Platform API Key ────────────────────────


async def _authenticate_api_key(api_key: str, request: Request, db: AsyncSession) -> User:
    """Authenticate via X-API-Key header."""
    hashed = hash_token(api_key)

    # Single JOIN query: key + user in one round-trip
    result = await db.execute(
        select(PlatformApiKey, User)
        .join(User, PlatformApiKey.user_id == User.id)
        .where(
            and_(PlatformApiKey.hashed_key == hashed, PlatformApiKey.is_active == True)  # noqa: E712
        )
    )
    row = result.one_or_none()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_API_KEY", "message": "Invalid or revoked API key"},
        )

    key_row, user = row

    # Check expiration (asyncpg returns aware datetimes for TIMESTAMP WITH TZ)
    if key_row.expires_at:
        exp = key_row.expires_at if key_row.expires_at.tzinfo else key_row.expires_at.replace(tzinfo=timezone.utc)
        if exp < datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "EXPIRED_API_KEY", "message": "API key has expired"},
            )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_NOT_FOUND", "message": "API key owner not found or inactive"},
        )

    # Schedule request_count increment as a background task so it doesn't
    # block the response.  Uses a dedicated session to avoid leaking the
    # request-scoped session into a post-response callback.
    now = datetime.now(timezone.utc)
    threshold = now - timedelta(minutes=5)
    last_used = key_row.last_used_at
    if last_used and not last_used.tzinfo:  # same normalisation as expires_at above
        last_used = last_used.replace(tzinfo=timezone.utc)
    needs_ts = not last_used or last_used < threshold
    key_id = key_row.id

    async def _bump_usage() -> None:
        try:
            async with AsyncSessionFactory() as bg_db:
                values: dict = {"request_count": PlatformApiKey.request_count + 1}
                if needs_ts:
                    values["last_used_at"] = now
                await bg_db.execute(
                    update(PlatformApiKey)
                    .where(PlatformApiKey.id == key_id)
                    .values(**values)
                )
                await bg_db.commit()
        except Exception:
            logger.warning("Failed to bump API key usage for key=%s", key_id, exc_info=True)

    asyncio.ensure_future(_bump_usage())

    # A key of an organization works while its owner is in it (core/key_scope).
    if key_row.org_id and await org_role(db, user.id, key_row.org_id) is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "KEY_ORG_LEFT", "message": "This API key belongs to an organization you are no longer in"},
        )
    key_scope.bind(key_scope.KeyScope(
        org_id=key_row.org_id, agent_ids=tuple(key_row.agent_ids) if key_row.agent_ids is not None else None))

    # Attach scopes, key ID, and user tier to request state
    request.state.api_key_scopes = key_row.scopes
    request.state.api_key_id = key_row.id
    request.state.api_key_tier = user.tier
    return user


async def get_current_user_or_api_key(
    request: Request,
    api_key: str | None = Security(_api_key_header),
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_optional),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Authenticate via either X-API-Key header or Bearer JWT token."""
    if api_key:
        return await _authenticate_api_key(api_key, request, db)
    if credentials:
        return await _authenticate_jwt(credentials, db)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "AUTH_REQUIRED", "message": "Provide an X-API-Key header or Bearer token"},
    )


def require_scope(scope: str) -> Callable[..., Coroutine[Any, Any, User]]:
    """Dependency factory — checks that the API key has the required scope.
    JWT-authenticated users get all scopes implicitly."""

    async def _check(
        request: Request,
        user: User = Depends(get_current_user_or_api_key),
    ) -> User:
        scopes = getattr(request.state, "api_key_scopes", None)
        if scopes is not None and scope not in scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "INSUFFICIENT_SCOPE", "message": f"API key missing required scope: {scope}"},
            )
        return user

    return _check
