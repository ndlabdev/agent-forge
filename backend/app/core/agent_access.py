"""Who may do what with an agent (docs/ORG_PLAN.md §7.3).

Access to an agent is one of four levels, each including the ones below:

- NONE
- USE — see what it is, run it, chat with it; your own runs and results.
- AUTOMATE — also run it unattended: your schedules, webhooks, widgets,
  batches (on the organization's credits for its agent).
- MANAGE — also change it: settings, versions, examples, notes, knowledge,
  evals, optimize, connect; share it; delete it.

A personal agent: its owner MANAGEs it, nobody else has access. An
organization's agent: its owner and admins MANAGE it; anyone else in the
organization has the level it was shared with them at (agent_assignments),
a viewer never more than USE; nobody outside the organization has any.
Having made an agent gives nothing by itself: a member who makes one is
given MANAGE as a share, which an admin can take back. Which organization
is selected in the app plays no part.
"""

from __future__ import annotations

from enum import IntEnum

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import key_scope
from app.models.agent import Agent
from app.models.agent_assignment import AgentAssignment
from app.models.org_member import OrgMember
from app.models.organization import Organization


class Access(IntEnum):
    NONE = 0
    USE = 1
    AUTOMATE = 2
    MANAGE = 3


LEVELS: dict[str, Access] = {"use": Access.USE, "automate": Access.AUTOMATE, "manage": Access.MANAGE}
# Who manages every agent of an organization, and its members.
ORG_MANAGERS = ("owner", "admin")
ROLES = ("owner", "admin", "member", "viewer")


def level_name(access: Access) -> str:
    return access.name.lower()


async def org_role(db: AsyncSession, user_id: str, org_id: str) -> str | None:
    """The person's role in an active organization, or None if they aren't in it."""
    return (await db.execute(
        select(OrgMember.role).join(Organization, Organization.id == OrgMember.org_id).where(
            OrgMember.org_id == org_id, OrgMember.user_id == user_id, Organization.is_active.is_(True),
        ))).scalar_one_or_none()


def cap(role: str, level: Access) -> Access:
    """What a share gives someone of this role: a viewer only ever uses."""
    return min(level, Access.USE) if role == "viewer" else level


async def access_to(db: AsyncSession, user_id: str, agent: Agent, *, include_deleted: bool = False) -> Access:
    """The person's level of access to *agent* (see the module docstring) —
    none outside the scope of the API key the request was made with (core/key_scope).
    *include_deleted*: what it would be were the agent not deleted (who may
    restore it — core/agent_trash)."""
    if (not agent.is_active and not include_deleted) or not key_scope.allows(agent):
        return Access.NONE
    if agent.org_id is None:
        return Access.MANAGE if agent.user_id == user_id else Access.NONE
    role = await org_role(db, user_id, agent.org_id)
    if role is None:
        return Access.NONE
    if role in ORG_MANAGERS:
        return Access.MANAGE
    level = (await db.execute(select(AgentAssignment.level).where(
        AgentAssignment.agent_id == agent.id, AgentAssignment.user_id == user_id,
        AgentAssignment.org_id == agent.org_id))).scalar_one_or_none()
    return cap(role, LEVELS.get(level or "", Access.NONE))


async def access_detail(db: AsyncSession, user_id: str, agent: Agent) -> dict:
    """Your access to *agent* and where it comes from, for the app to say
    (docs/ORG_PLAN.md §7.5): {access, via, role, shared_by, shared_at}.
    via: "owner" (your personal agent), "role" (the organization's owner or
    an admin: *role* says which), "share" (shared with you: by whom, when),
    or None (no access)."""
    out: dict = {"access": "none", "via": None, "role": None, "shared_by": None, "shared_at": None}
    if not agent.is_active:
        return out
    if agent.org_id is None:
        if agent.user_id == user_id:
            out.update(access="manage", via="owner")
        return out
    role = await org_role(db, user_id, agent.org_id)
    out["role"] = role
    if role is None:
        return out
    if role in ORG_MANAGERS:
        out.update(access="manage", via="role")
        return out
    from app.models.user import User
    row = (await db.execute(
        select(AgentAssignment.level, AgentAssignment.assigned_at, User.name)
        .outerjoin(User, User.id == AgentAssignment.shared_by)
        .where(AgentAssignment.agent_id == agent.id, AgentAssignment.user_id == user_id,
               AgentAssignment.org_id == agent.org_id))).one_or_none()
    if row is None:
        return out
    level = cap(role, LEVELS.get(row.level, Access.NONE))
    # Who shared it, by name: email addresses are for the owner and admins (§11.6).
    out.update(access=level_name(level), via="share", shared_by=row.name,
               shared_at=row.assigned_at.isoformat() if row.assigned_at else None)
    return out


async def access_levels(db: AsyncSession, user_id: str, agents: list[Agent]) -> dict[str, str]:
    """{agent id: your access} for a list (agents you have none on are left
    out) — a fixed number of queries, whatever the list's length."""
    out: dict[str, str] = {}
    org_ids = {a.org_id for a in agents if a.org_id}
    roles: dict[str, str] = {}
    if org_ids:
        roles = dict((await db.execute(
            select(OrgMember.org_id, OrgMember.role).join(Organization, Organization.id == OrgMember.org_id).where(
                OrgMember.user_id == user_id, OrgMember.org_id.in_(org_ids), Organization.is_active.is_(True)))).all())
    shared_ids = [a.id for a in agents if a.org_id and roles.get(a.org_id) not in (None, *ORG_MANAGERS)]
    shares: dict[str, str] = {}
    if shared_ids:
        shares = dict((await db.execute(select(AgentAssignment.agent_id, AgentAssignment.level).where(
            AgentAssignment.user_id == user_id, AgentAssignment.agent_id.in_(shared_ids)))).all())
    for a in agents:
        if a.org_id is None:
            level = Access.MANAGE if a.user_id == user_id else Access.NONE
        else:
            role = roles.get(a.org_id)
            if role is None:
                level = Access.NONE
            elif role in ORG_MANAGERS:
                level = Access.MANAGE
            else:
                level = cap(role, LEVELS.get(shares.get(a.id, ""), Access.NONE))
        if level > Access.NONE:
            out[a.id] = level_name(level)
    return out


def accessible_agents(user_id: str, need: Access = Access.USE) -> ColumnElement[bool]:
    """SQL condition: agents the person has at least *need* on — the same rule
    as access_to, for lists (one query, no per-agent lookups). Active agents
    are the caller's to require."""
    personal = and_(Agent.org_id.is_(None), Agent.user_id == user_id)
    active_membership = select(OrgMember.org_id).join(Organization, Organization.id == OrgMember.org_id).where(
        OrgMember.user_id == user_id, Organization.is_active.is_(True))
    managed_orgs = active_membership.where(OrgMember.role.in_(ORG_MANAGERS))
    # Shares count in organizations the person is still in — a viewer's only for using.
    sharing_orgs = active_membership if need <= Access.USE else active_membership.where(OrgMember.role != "viewer")
    shared = select(AgentAssignment.agent_id).where(
        AgentAssignment.user_id == user_id,
        AgentAssignment.level.in_([name for name, lvl in LEVELS.items() if lvl >= need]))
    return and_(key_scope.agents_sql(), or_(
        personal,
        Agent.org_id.in_(managed_orgs),
        and_(Agent.org_id.in_(sharing_orgs), Agent.id.in_(shared)),
    ))


def step_space(owner_id: str, org_id: str | None) -> ColumnElement[bool]:
    """SQL condition on Agent: the agents that may be steps of a multi-step
    agent of *owner_id* / *org_id* — an organization's agent: any of its
    organization's (the organization owns them, whoever made them); a personal
    agent: its owner's own personal ones (docs/ORG_PLAN.md L6)."""
    if org_id:
        return Agent.org_id == org_id
    return and_(Agent.org_id.is_(None), Agent.user_id == owner_id)


def delegable(owner_id: str, org_id: str | None, user_id: str) -> ColumnElement[bool]:
    """SQL condition on Agent: the agents a coordinator of *owner_id* / *org_id*
    may hand work to, for *user_id* (who sets it up, or who runs it): of its own
    space, as a step (step_space) — never a person's agents inside an
    organization's flow, nor the organization's credits for a personal one —
    and ones *user_id* may use."""
    return and_(step_space(owner_id, org_id), accessible_agents(user_id, Access.USE))


async def approval_for_managers(db: AsyncSession, user_id: str, agent: Agent) -> bool:
    """Whether an approval in *user_id*'s run of *agent* waits for its
    managers: they set what needs approving; someone who may only use the
    agent doesn't approve their own run (docs/ORG_PLAN.md F7)."""
    if agent.org_id is None:
        return False
    return await access_to(db, user_id, agent) < Access.MANAGE


async def managers_of(db: AsyncSession, agent: Agent) -> list[str]:
    """Who manages *agent*: its owner (personal); else its organization's
    owner and admins, and those it is shared with at manage (not viewers)."""
    if agent.org_id is None:
        return [agent.user_id]
    members = select(OrgMember.user_id).join(Organization, Organization.id == OrgMember.org_id).where(
        OrgMember.org_id == agent.org_id, Organization.is_active.is_(True))
    by_role = (await db.execute(members.where(OrgMember.role.in_(ORG_MANAGERS)))).scalars().all()
    by_share = (await db.execute(select(AgentAssignment.user_id).where(
        AgentAssignment.agent_id == agent.id, AgentAssignment.level == "manage",
        AgentAssignment.user_id.in_(members.where(OrgMember.role == "member"))))).scalars().all()
    return list(dict.fromkeys([*by_role, *by_share]))


async def managers_of_many(db: AsyncSession, agents: list[Agent]) -> dict[str, list[str]]:
    """managers_of for many agents at once (by agent id): one query per
    organization and one for the shares, not two per agent."""
    out: dict[str, list[str]] = {a.id: [a.user_id] for a in agents if a.org_id is None}
    in_orgs = [a for a in agents if a.org_id is not None]
    if not in_orgs:
        return out
    org_ids = {a.org_id for a in in_orgs}
    rows = (await db.execute(
        select(OrgMember.org_id, OrgMember.user_id, OrgMember.role)
        .join(Organization, Organization.id == OrgMember.org_id)
        .where(OrgMember.org_id.in_(org_ids), Organization.is_active.is_(True),
               OrgMember.role.in_([*ORG_MANAGERS, "member"]))
    )).all()
    by_role: dict[str, list[str]] = {}
    members: dict[str, set[str]] = {}
    for org_id, user_id, role in rows:
        if role in ORG_MANAGERS:
            by_role.setdefault(org_id, []).append(user_id)
        else:
            members.setdefault(org_id, set()).add(user_id)
    shares: dict[str, list[str]] = {}
    for agent_id, user_id in (await db.execute(select(AgentAssignment.agent_id, AgentAssignment.user_id).where(
            AgentAssignment.agent_id.in_([a.id for a in in_orgs]), AgentAssignment.level == "manage"))).all():
        shares.setdefault(agent_id, []).append(user_id)
    for a in in_orgs:
        shared = [u for u in shares.get(a.id, []) if u in members.get(a.org_id, set())]
        out[a.id] = list(dict.fromkeys([*by_role.get(a.org_id, []), *shared]))
    return out


async def can_run_unattended(db: AsyncSession, user_id: str, agent: Agent) -> bool:
    """Whether a schedule, webhook or widget of *user_id* may still run *agent*
    — nobody is signed in to ask: they need AUTOMATE on it, now."""
    return await access_to(db, user_id, agent) >= Access.AUTOMATE


async def plan_of(db: AsyncSession, agent: Agent, user) -> str:
    """The plan a run of *agent* goes by: its organization's (while active), or the person's."""
    if agent.org_id:
        tier = (await db.execute(select(Organization.tier).where(
            Organization.id == agent.org_id, Organization.is_active.is_(True)))).scalar_one_or_none()
        if tier:
            return tier
    return user.tier


async def manages_org_of(db: AsyncSession, agent: Agent, user_id: str) -> bool:
    """Whether *user_id* is the owner or an admin of the organization *agent*
    belongs to — they see, pause and delete what members run it with (never
    run it as them)."""
    if not agent.org_id:
        return False
    return await org_role(db, user_id, agent.org_id) in ORG_MANAGERS


async def stop_unattended(db: AsyncSession, user_id: str | None, agent_ids, why: str) -> None:
    """Someone can no longer run these agents unattended (their share was
    lowered or taken back, or they became a viewer): their schedules on them
    pause, their webhooks and widgets turn off — now, not when they next fire.
    *user_id* None: everyone's (the organization is deleted).
    *agent_ids*: a list or a select of agent ids. The caller commits."""
    from sqlalchemy import true, update
    from app.core import widgets
    from app.models.agent_schedule import AgentSchedule
    from app.models.agent_webhook import AgentWebhook
    from app.models.agent_widget import AgentWidget
    from app.workers.schedule_runner import PAUSED_ACCESS

    def whose(model):
        return model.user_id == user_id if user_id else true()
    await db.execute(update(AgentSchedule).where(
        whose(AgentSchedule), AgentSchedule.is_active.is_(True), AgentSchedule.agent_id.in_(agent_ids),
    ).values(is_active=False, next_run_at=None, paused_reason=PAUSED_ACCESS, paused_detail=why[:500]))
    await db.execute(update(AgentWebhook).where(
        whose(AgentWebhook), AgentWebhook.is_active.is_(True), AgentWebhook.agent_id.in_(agent_ids),
    ).values(is_active=False))
    keys = (await db.execute(update(AgentWidget).where(
        whose(AgentWidget), AgentWidget.is_active.is_(True), AgentWidget.agent_id.in_(agent_ids),
    ).values(is_active=False).returning(AgentWidget.widget_key))).scalars().all()
    await widgets.forget_public_view(*keys)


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
