"""Whose resources are whose: personal resources and an organization's.

One place decides it for secrets, custom tools and MCP servers
(docs/ORG_PLAN.md §7):

- A resource is **personal** (``org_id IS NULL``): only the person who made
  it sees and manages it, and only their personal agents use it.
- Or it is an **organization's** (``org_id`` set): the organization owns it.
  Its members see it; only its owner and admins manage it — not whoever made
  it, and nobody who has left. Only the organization's own agents use it.

At run time the scope is the **agent's**: an organization's agent uses its
organization's resources, a personal agent its owner's personal ones. Never
the organization the person happens to have selected in the app
(``users.active_org_id``) — that is only what the app shows.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import ColumnElement, Select, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.org_member import OrgMember
from app.models.organization import Organization

# Who manages an organization's shared resources.
MANAGERS = frozenset({"owner", "admin"})


@dataclass(frozen=True)
class Scope:
    """What a run may use: the resources of *org_id* when it is an
    organization's agent, else *user_id*'s personal ones."""
    user_id: str
    org_id: str | None

    @classmethod
    def of_run(cls, user_id: str, agent_org_id: str | None) -> Scope:
        return cls(user_id=user_id, org_id=agent_org_id)


def usable(model, scope: Scope) -> ColumnElement[bool]:
    """SQL condition: rows of *model* (Secret, CustomTool, McpServer) a run in
    *scope* may use."""
    if scope.org_id:
        return model.org_id == scope.org_id
    return and_(model.user_id == scope.user_id, model.org_id.is_(None))


def visible(model, user_id: str, org_id: str | None) -> ColumnElement[bool]:
    """SQL condition: rows of *model* the person sees in the app — their
    personal ones, and those of *org_id* (an organization they are a member
    of: pass it from get_active_org, never users.active_org_id unchecked)."""
    personal = and_(model.user_id == user_id, model.org_id.is_(None))
    return personal if not org_id else (personal | (model.org_id == org_id))


def seen_org(org_data) -> str | None:
    """The organization whose shared resources (secrets, custom tools, MCP
    servers, knowledge bases) someone sees in their lists: the selected one —
    not for a viewer, who only uses agents shared with them and never sees
    what they are built from (docs/ORG_PLAN.md §7.4 C). *org_data*: get_active_org's."""
    if not org_data:
        return None
    member, org = org_data
    return None if member.role == "viewer" else org.id


async def org_role(db: AsyncSession, user_id: str, org_id: str) -> str | None:
    """The person's role in an active organization, or None if they aren't in it."""
    return (await db.execute(
        select(OrgMember.role).join(Organization, Organization.id == OrgMember.org_id).where(
            OrgMember.org_id == org_id, OrgMember.user_id == user_id, Organization.is_active.is_(True),
        ))).scalar_one_or_none()


async def can_manage(db: AsyncSession, user_id: str, resource) -> bool:
    """Whether the person may change or delete *resource*: their own personal
    one, or one of an organization where they are its owner or an admin."""
    if resource.org_id is None:
        return resource.user_id == user_id
    return await org_role(db, user_id, resource.org_id) in MANAGERS


async def can_share_with_org(db: AsyncSession, user_id: str, org_id: str | None) -> bool:
    """Whether the person may make a resource the organization's (owner, admin)."""
    return bool(org_id) and await org_role(db, user_id, org_id) in MANAGERS


def usable_prompts(owner_id: str, org_id: str | None) -> ColumnElement[bool]:
    """SQL condition on PromptTemplate: the Prompt Library prompts an agent of
    *owner_id* / *org_id* may use — checked when it is linked and again on
    every run. An organization's agent: its organization's only, never
    someone's personal prompt (like knowledge, F18). A personal agent: its
    owner's own, or one of an organization its owner is in (not as a viewer) —
    so a prompt stops working for them the day they leave."""
    from app.models.prompt_template import PromptTemplate
    if org_id:
        return PromptTemplate.org_id == org_id
    member_of = (select(OrgMember.org_id)
                 .join(Organization, Organization.id == OrgMember.org_id)
                 .where(OrgMember.user_id == owner_id, OrgMember.role != "viewer",
                        Organization.is_active.is_(True)))
    return or_(and_(PromptTemplate.user_id == owner_id, PromptTemplate.org_id.is_(None)),
               PromptTemplate.org_id.in_(member_of))


def usable_kbs_of(agent) -> Select:
    """Ids of the knowledge bases a run of *agent* reads: those attached to it
    that are of its scope (an organization's agent, its organization's; a
    personal agent, its owner's own) — an attachment from before this rule, of
    another scope, is not read (docs/ORG_PLAN.md F18)."""
    from app.models.agent_knowledge_base import AgentKnowledgeBase
    from app.models.knowledge_base import KnowledgeBase
    return (select(AgentKnowledgeBase.kb_id)
            .join(KnowledgeBase, KnowledgeBase.id == AgentKnowledgeBase.kb_id)
            .where(AgentKnowledgeBase.agent_id == agent.id, KnowledgeBase.is_active.is_(True),
                   usable(KnowledgeBase, Scope.of_run(agent.user_id, agent.org_id))))
