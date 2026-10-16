"""Who may still run an agent when nobody is signed in to ask — a schedule
firing, a webhook being triggered. Stricter than get_owned_agent: an
organization's agent needs a current membership, whoever made it."""

from __future__ import annotations

from sqlalchemy import ColumnElement, and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.org_member import OrgMember
from app.models.organization import Organization


def own_agents(user_id: str) -> ColumnElement[bool]:
    """SQL condition: agents *user_id* made that are still theirs to use — their
    personal agents, and an active organization's while they are still in it.
    (Having made an organization's agent gives nothing once you have left.)"""
    still_in = select(OrgMember.org_id).join(Organization, Organization.id == OrgMember.org_id).where(
        OrgMember.user_id == user_id, Organization.is_active.is_(True))
    return and_(Agent.user_id == user_id, or_(Agent.org_id.is_(None), Agent.org_id.in_(still_in)))


async def can_use_agent(db: AsyncSession, user_id: str, agent: Agent) -> bool:
    """Whether *user_id* may still run *agent*: their own personal agent, or an
    agent of an active organization they are still in — as its owner, assigned
    to the agent, or as the one who made it."""
    if not agent.org_id:
        return agent.user_id == user_id
    from app.models.agent_assignment import AgentAssignment
    role = (await db.execute(
        select(OrgMember.role).join(Organization, Organization.id == OrgMember.org_id).where(
            OrgMember.org_id == agent.org_id, OrgMember.user_id == user_id,
            Organization.is_active.is_(True)))).scalar_one_or_none()
    if role is None:
        return False
    if role == "owner" or agent.user_id == user_id:
        return True
    return bool((await db.execute(select(exists().where(
        AgentAssignment.agent_id == agent.id, AgentAssignment.user_id == user_id,
        AgentAssignment.org_id == agent.org_id)))).scalar())


async def plan_of(db: AsyncSession, agent: Agent, user) -> str:
    """The plan a run of *agent* goes by: its organization's (while active), or the person's."""
    if agent.org_id:
        tier = (await db.execute(select(Organization.tier).where(
            Organization.id == agent.org_id, Organization.is_active.is_(True)))).scalar_one_or_none()
        if tier:
            return tier
    return user.tier


async def owns_org_of(db: AsyncSession, agent: Agent, user_id: str) -> bool:
    """Whether *user_id* owns the organization *agent* belongs to — they see,
    pause and delete what members run it with (never run it as them)."""
    if not agent.org_id:
        return False
    return (await db.execute(select(OrgMember.id).where(
        OrgMember.org_id == agent.org_id, OrgMember.user_id == user_id, OrgMember.role == "owner",
    ))).scalar_one_or_none() is not None


async def stop_for_org_exit(db: AsyncSession, org_id: str, user_id: str) -> None:
    """Someone left, or was removed from, an organization: what runs its agents
    on their behalf stops now — their schedules, webhooks and widgets on its agents.
    The caller commits."""
    from app.workers.schedule_runner import pause_for_org_exit
    from app.core.webhooks import disable_for_org_exit
    from app.core.widgets import disable_for_org_exit as disable_widgets
    await pause_for_org_exit(db, org_id, user_id)
    await disable_for_org_exit(db, org_id, user_id)
    await disable_widgets(db, org_id, user_id)
