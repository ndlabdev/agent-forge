import logging

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, select

from app.core.database import get_db
from app.models.agent import Agent
from app.models.agent_assignment import AgentAssignment
from app.models.org_member import OrgMember
from app.models.organization import Organization
from app.models.user import User
from app.utils.security import decode_token

logger = logging.getLogger(__name__)
_bearer = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    payload = decode_token(credentials.credentials)

    if payload.get("type") != "access":
        logger.warning("invalid_token_type")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Invalid token type"},
        )

    user_id: str | None = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Token missing subject"},
        )

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        logger.warning("auth_user_not_found user=%s", user_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_NOT_FOUND", "message": "User not found or inactive"},
        )

    return user


async def get_owned_agent(agent_id: str, user_id: str, db: AsyncSession, user: User | None = None) -> Agent:
    """Verify agent exists and user has access (personal or org).

    Args:
        agent_id: The agent to look up.
        user_id: The requesting user's ID.
        db: Database session.
        user: Optional User object (to read active_org_id). If not provided,
              will be fetched from DB.
    """
    _not_found = HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found"},
    )

    # 1. Direct ownership (personal agent or org agent they created)
    result = await db.execute(
        select(Agent).where(
            and_(Agent.id == agent_id, Agent.user_id == user_id, Agent.is_active == True)  # noqa: E712
        )
    )
    agent = result.scalar_one_or_none()
    if agent:
        return agent

    # 2. Org access via active_org_id
    if not user:
        user_result = await db.execute(select(User).where(User.id == user_id))
        user = user_result.scalar_one_or_none()
    if not user or not user.active_org_id:
        raise _not_found

    org_data = await get_active_org(user, db)
    if not org_data:
        raise _not_found
    member, org = org_data

    # Load the agent
    agent_result = await db.execute(
        select(Agent).where(and_(Agent.id == agent_id, Agent.is_active == True))  # noqa: E712
    )
    agent = agent_result.scalar_one_or_none()
    if not agent or agent.org_id != org.id:
        raise _not_found

    # Owner sees all org agents
    if member.role == "owner":
        return agent

    # Member must be explicitly assigned
    assign_result = await db.execute(
        select(AgentAssignment.id).where(
            and_(
                AgentAssignment.agent_id == agent_id,
                AgentAssignment.user_id == user_id,
                AgentAssignment.org_id == org.id,
            )
        )
    )
    if not assign_result.scalar_one_or_none():
        raise _not_found

    return agent


async def get_active_org(user: User, db: AsyncSession) -> tuple[OrgMember, Organization] | None:
    """Return (OrgMember, Organization) for the user's active org, or None."""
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
