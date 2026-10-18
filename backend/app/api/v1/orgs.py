import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, delete, select, update
from sqlalchemy.orm import aliased

from app.api.deps import get_active_org, get_current_user, require_org_manager, require_org_member, require_org_owner
from app.core.database import get_db
from app.core.agent_access import LEVELS, Access, access_to, cap, org_role, stop_unattended
from app.core.permissions import ASSIGNABLE_ROLES, LEVEL_CAPABILITIES, ROLE_CAPABILITIES, ROLES, outranks
from app.utils.activity import record_activity
from app.core.rate_limit import accept_invitation_rate_limit, invite_rate_limit, org_create_rate_limit
from app.models.agent import Agent
from app.models.agent_assignment import AgentAssignment
from app.models.org_invitation import OrgInvitation
from app.models.notification import Notification
from app.models.org_member import OrgMember
from app.models.organization import Organization
from app.models.user import User
from app.schemas.role import RoleAssign
from app.schemas.org import (
    AssignRequest,
    InviteRequest,
    OrgCreate,
    OrgInvitationOut,
    OrgMemberOut,
    OrgOut,
    OrgWithRoleOut,
)
from app.schemas.responses import (
    MessageResponse,
    OrgInvitationListResponse,
    OrgMemberListResponse,
    OrgResponse,
    OrgWithRoleListResponse,
)

router = APIRouter()
logger = logging.getLogger(__name__)


# ── Create org ────────────────────────────────────────────────


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create an organization", response_model=OrgResponse)
async def create_org(
    body: OrgCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(org_create_rate_limit),
) -> dict:
    # Check slug uniqueness
    slug_result = await db.execute(select(Organization.id).where(Organization.slug == body.slug))
    if slug_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "SLUG_TAKEN", "message": "This slug is already taken"},
        )

    org = Organization(
        name=body.name,
        slug=body.slug,
        owner_id=current_user.id,
        # New orgs start free; the org subscription webhook promotes the tier
        # once a Business/Pro plan is actually paid for. Defaulting to "business"
        # handed out paid-tier compute (model routing, 100x concurrency, higher
        # multimodal limits) to anyone who created an org — esp. via BYOK.
        tier="free",
    )
    db.add(org)
    await db.flush()

    member = OrgMember(
        org_id=org.id,
        user_id=current_user.id,
        role="owner",
        joined_at=datetime.now(timezone.utc),
    )
    db.add(member)

    # Auto-switch to the new org
    current_user.active_org_id = org.id

    await db.commit()
    await db.refresh(org)

    return {"status": "success", "data": OrgOut.model_validate(org).model_dump()}


# ── My organizations ────────────────────────────────────────


@router.get("/mine", summary="List all organizations the user belongs to", response_model=OrgWithRoleListResponse)
async def list_my_orgs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(Organization, OrgMember.role)
        .join(OrgMember, OrgMember.org_id == Organization.id)
        .where(
            and_(
                OrgMember.user_id == current_user.id,
                Organization.is_active == True,  # noqa: E712
            )
        )
        .order_by(Organization.created_at.desc())
    )
    rows = result.all()
    data = []
    for org, role in rows:
        d = OrgWithRoleOut(
            id=org.id,
            name=org.name,
            slug=org.slug,
            credits=org.credits,
            tier=org.tier,
            owner_id=org.owner_id,
            is_active=org.is_active,
            role=role,
            created_at=org.created_at,
            updated_at=org.updated_at,
        ).model_dump()
        data.append(d)

    return {"status": "success", "data": data}


# ── Switch active org ───────────────────────────────────────


@router.post("/{org_id}/switch", summary="Switch the active organization", response_model=MessageResponse)
async def switch_org(
    org_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Verify user is a member of this org
    result = await db.execute(
        select(OrgMember).where(
            and_(
                OrgMember.org_id == org_id,
                OrgMember.user_id == current_user.id,
            )
        )
    )
    member = result.scalar_one_or_none()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_A_MEMBER", "message": "You are not a member of this organization"},
        )

    # Verify org is active
    org_result = await db.execute(
        select(Organization).where(and_(Organization.id == org_id, Organization.is_active == True))  # noqa: E712
    )
    if not org_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ORG_NOT_FOUND", "message": "Organization not found"},
        )

    current_user.active_org_id = org_id
    await db.commit()

    return {"status": "success", "message": "Switched active organization"}


# ── Deselect org (go personal) ──────────────────────────────


@router.post("/deselect", summary="Deselect active organization (switch to personal)", response_model=MessageResponse)
async def deselect_org(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    current_user.active_org_id = None
    await db.commit()
    return {"status": "success", "message": "Switched to personal account"}


# ── Get current org ──────────────────────────────────────────


@router.get("/current", summary="Get user's active organization", response_model=OrgResponse)
async def get_current_org(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_data = await get_active_org(current_user, db)
    if not org_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_IN_ORG", "message": "You are not in an organization"},
        )
    member, org = org_data
    data = OrgOut.model_validate(org).model_dump()
    data["role"] = member.role
    return {"status": "success", "data": data}


# ── Invitations ──────────────────────────────────────────────


@router.post("/invitations", status_code=status.HTTP_201_CREATED, summary="Invite a member by email", response_model=MessageResponse)
async def invite_member(
    body: InviteRequest,
    manager: tuple[User, OrgMember, Organization] = Depends(require_org_manager),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(invite_rate_limit),
) -> dict:
    current_user, actor, org = manager
    # Only to a role below your own: an admin invites members and viewers (core/permissions).
    if not outranks(actor.role, body.role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ROLE_REQUIRED", "need": "owner",
            "message": f"Only someone above {body.role} can invite one"})

    # Check if email is already a member of this org
    existing_user = await db.execute(select(User).where(User.email == body.email))
    user = existing_user.scalar_one_or_none()
    if user:
        member_check = await db.execute(
            select(OrgMember.id).where(and_(OrgMember.org_id == org.id, OrgMember.user_id == user.id))
        )
        if member_check.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "ALREADY_MEMBER", "message": "This user is already a member"},
            )

    # Check for existing pending invitation
    pending_check = await db.execute(
        select(OrgInvitation.id).where(
            and_(
                OrgInvitation.org_id == org.id,
                OrgInvitation.email == body.email,
                OrgInvitation.accepted_at.is_(None),
                OrgInvitation.expires_at > datetime.now(timezone.utc),
            )
        )
    )
    if pending_check.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "INVITE_PENDING", "message": "An invitation is already pending for this email"},
        )

    invitation = OrgInvitation(
        org_id=org.id,
        email=body.email,
        role=body.role,
        token=secrets.token_urlsafe(48),
        invited_by=current_user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(invitation)
    await record_activity(
        db, org_id=org.id, actor_id=current_user.id, event_type="member.invited", target_type="invitation",
        target_id=None, target_name=body.email, summary=f"invited {body.email} as {body.role}",
    )
    await db.commit()

    return {"status": "success", "message": "Invitation sent"}


@router.get("/invitations", summary="List pending invitations", response_model=OrgInvitationListResponse)
async def list_invitations(
    manager: tuple[User, OrgMember, Organization] = Depends(require_org_manager),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _, _, org = manager
    result = await db.execute(
        select(OrgInvitation).where(
            and_(
                OrgInvitation.org_id == org.id,
                OrgInvitation.accepted_at.is_(None),
                OrgInvitation.expires_at > datetime.now(timezone.utc),
            )
        ).order_by(OrgInvitation.created_at.desc())
        .limit(100)
    )
    invitations = result.scalars().all()
    return {
        "status": "success",
        "data": [OrgInvitationOut.model_validate(i).model_dump() for i in invitations],
    }


@router.post("/invitations/{token}/accept", summary="Accept an invitation", response_model=MessageResponse)
async def accept_invitation(
    token: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(accept_invitation_rate_limit),
) -> dict:
    result = await db.execute(
        select(OrgInvitation).where(
            and_(
                OrgInvitation.token == token,
                OrgInvitation.accepted_at.is_(None),
                OrgInvitation.expires_at > datetime.now(timezone.utc),
            )
        )
    )
    invitation = result.scalar_one_or_none()
    if not invitation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "INVITE_NOT_FOUND", "message": "Invitation not found or expired"},
        )

    # Verify email matches
    if current_user.email != invitation.email:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "EMAIL_MISMATCH", "message": "This invitation was sent to a different email address"},
        )

    # Check if already a member of this specific org
    existing_member = await db.execute(
        select(OrgMember.id).where(
            and_(OrgMember.org_id == invitation.org_id, OrgMember.user_id == current_user.id)
        )
    )
    if existing_member.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "ALREADY_MEMBER", "message": "You are already a member of this organization"},
        )

    invitation.accepted_at = datetime.now(timezone.utc)

    member = OrgMember(
        org_id=invitation.org_id,
        user_id=current_user.id,
        role=invitation.role,
        invited_at=invitation.created_at,
        joined_at=datetime.now(timezone.utc),
    )
    db.add(member)

    # Auto-switch to the joined org
    current_user.active_org_id = invitation.org_id

    await db.commit()

    await record_activity(
        db, org_id=invitation.org_id, actor_id=current_user.id,
        event_type="member.joined", target_type="member",
        target_id=current_user.id, target_name=_named(current_user),
        summary=f"{_named_first(current_user)} joined the organization",
    )
    await db.commit()

    return {"status": "success", "message": "You have joined the organization"}


# ── Members ──────────────────────────────────────────────────


@router.get("/members", summary="List organization members", response_model=OrgMemberListResponse)
async def list_members(
    membership: tuple[User, OrgMember, Organization] = Depends(require_org_member),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Everyone in the organization sees who is in it and their roles; email
    addresses only its owner and admins (docs/ORG_PLAN.md §7.4)."""
    _, me, org = membership
    show_email = me.role in ("owner", "admin")
    result = await db.execute(
        select(OrgMember, User.email, User.name)
        .join(User, OrgMember.user_id == User.id)
        .where(and_(OrgMember.org_id == org.id, User.is_active == True))  # noqa: E712
        .order_by(OrgMember.joined_at.asc())
        .limit(200)
    )
    rows = result.all()
    data = []
    for member, email, name in rows:
        d = OrgMemberOut(
            user_id=member.user_id,
            email=email if show_email or member.user_id == me.user_id else None,
            name=name,
            role=member.role,
            joined_at=member.joined_at,
        ).model_dump()
        data.append(d)

    return {"status": "success", "data": data}


@router.delete("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove a member")
async def remove_member(
    user_id: str,
    manager: tuple[User, OrgMember, Organization] = Depends(require_org_manager),
    db: AsyncSession = Depends(get_db),
) -> None:
    current_user, actor, org = manager

    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "CANNOT_REMOVE_SELF", "message": "You can't remove yourself — leave the organization instead."},
        )

    result = await db.execute(
        select(OrgMember).where(and_(OrgMember.org_id == org.id, OrgMember.user_id == user_id))
    )
    member = result.scalar_one_or_none()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MEMBER_NOT_FOUND", "message": "Member not found"},
        )
    if not outranks(actor.role, member.role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ROLE_REQUIRED", "need": "owner",
            "message": f"Only someone above {member.role} can remove one"})

    # Remove agent assignments for this member
    await db.execute(
        delete(AgentAssignment).where(
            and_(AgentAssignment.org_id == org.id, AgentAssignment.user_id == user_id)
        )
    )
    # What runs the organization's agents on their behalf stops with their membership.
    from app.core.agent_access import stop_for_org_exit
    await stop_for_org_exit(db, org.id, user_id)

    # Get member name before deletion for activity feed
    removed_user = await db.get(User, user_id)
    removed_name = _named(removed_user)

    await db.delete(member)
    _tell(db, user_id, current_user.id, f"You were removed from {org.name}",
          f"{_named_first(current_user)} removed you. Its agents, secrets and tools are no longer yours "
          "to use; your schedules, webhooks and widgets on its agents stopped.")

    # Clear the removed member's active_org_id if it pointed to this org
    await db.execute(
        update(User).where(
            and_(User.id == user_id, User.active_org_id == org.id)
        ).values(active_org_id=None)
    )

    await db.commit()

    await record_activity(
        db, org_id=org.id, actor_id=current_user.id,
        event_type="member.removed", target_type="member",
        target_id=user_id, target_name=removed_name,
        summary=f"removed {removed_name} from the organization",
    )
    await db.commit()


# ── Leave org ────────────────────────────────────────────────


@router.post("/leave", summary="Leave the active organization", response_model=MessageResponse)
async def leave_org(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_data = await get_active_org(current_user, db)
    if not org_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_IN_ORG", "message": "You are not in an organization"},
        )
    member, org = org_data

    if member.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "OWNER_CANNOT_LEAVE", "message": "Owner cannot leave. Delete the org instead."},
        )

    await db.execute(
        delete(AgentAssignment).where(
            and_(AgentAssignment.org_id == org.id, AgentAssignment.user_id == current_user.id)
        )
    )
    # What runs the organization's agents on their behalf stops with their membership.
    from app.core.agent_access import stop_for_org_exit
    await stop_for_org_exit(db, org.id, current_user.id)
    await db.delete(member)

    # Clear active org
    current_user.active_org_id = None

    await db.commit()

    return {"status": "success", "message": "You have left the organization"}


# ── Delete org ───────────────────────────────────────────────


@router.delete("", status_code=status.HTTP_204_NO_CONTENT, summary="Delete organization (soft delete)")
async def delete_org(
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
) -> None:
    current_user, _, org = owner_data

    # Deactivate all org agents
    await db.execute(
        update(Agent).where(Agent.org_id == org.id).values(is_active=False)
    )

    # Clear active_org_id for all members of this org
    member_ids_result = await db.execute(
        select(OrgMember.user_id).where(OrgMember.org_id == org.id)
    )
    member_ids = [row[0] for row in member_ids_result.all()]
    if member_ids:
        await db.execute(
            update(User).where(
                and_(User.id.in_(member_ids), User.active_org_id == org.id)
            ).values(active_org_id=None)
        )

    # Remove all members and assignments
    await db.execute(delete(AgentAssignment).where(AgentAssignment.org_id == org.id))
    await db.execute(delete(OrgMember).where(OrgMember.org_id == org.id))

    org.is_active = False
    await db.commit()


# ── Sharing an agent ─────────────────────────────────────────


async def _share(db: AsyncSession, org_id: str, agent_id: str, user_id: str, level: str,
                 shared_by: str | None = None) -> str | None:
    """Share *agent_id* with *user_id* at *level* (create or change), as
    *shared_by*. Returns the level it had before, or None. The caller commits."""
    existing = (await db.execute(select(AgentAssignment).where(
        AgentAssignment.org_id == org_id, AgentAssignment.agent_id == agent_id,
        AgentAssignment.user_id == user_id))).scalar_one_or_none()
    if existing is None:
        db.add(AgentAssignment(org_id=org_id, agent_id=agent_id, user_id=user_id, level=level, shared_by=shared_by))
        return None
    before = existing.level
    existing.level = level
    existing.shared_by = shared_by
    return before


_LEVEL_WORDS = {
    "use": "use it — run it and chat with it",
    "automate": "use it and run it unattended — schedules, webhooks, widgets, batches",
    "manage": "manage it — change its settings, share it, decide its approvals",
}


def _named(user: User | None) -> str:
    """Someone as the whole organization may see them — in its activity log
    and in what it tells people: by name, never by email address (those are
    for its owner and admins, docs/ORG_PLAN.md §11.6)."""
    return (user.name if user else None) or "a member"


def _named_first(user: User | None) -> str:
    """_named, to begin a sentence with."""
    name = _named(user)
    return name[:1].upper() + name[1:]


def _tell(db: AsyncSession, user_id: str, actor_id: str, title: str, body: str, agent_id: str | None = None) -> None:
    """Tell someone their access changed (not whoever changed it). The caller commits."""
    if user_id != actor_id:
        db.add(Notification(user_id=user_id, agent_id=agent_id, event="access_changed",
                            title=title[:200], body=body[:500]))


async def _shared_agent(db: AsyncSession, agent_id: str, user: User) -> tuple[Agent, str]:
    """An organization's agent that *user* manages — who may share it — and
    their role in its organization. The organization is the agent's, not the
    one selected in the app (docs/ORG_PLAN.md §7.1)."""
    agent = (await db.execute(select(Agent).where(
        Agent.id == agent_id, Agent.is_active.is_(True)))).scalar_one_or_none()
    access = await access_to(db, user.id, agent) if agent else Access.NONE
    if access == Access.NONE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "AGENT_NOT_FOUND", "message": "Agent not found"})
    if agent.org_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "PERSONAL_AGENT", "message": "A personal agent is only yours: it can't be shared"})
    if access < Access.MANAGE:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ACCESS_REQUIRED", "need": "manage",
            "message": "Only those who manage this agent can share it"})
    return agent, await org_role(db, user.id, agent.org_id)


def _person(name: str | None, email: str | None, show_email: bool) -> str | None:
    """How someone is named to others: their name; their email only to the
    organization's owner and admins (docs/ORG_PLAN.md §11.6)."""
    return name or (email if show_email else None)


@router.post("/agents/{agent_id}/assign", status_code=status.HTTP_201_CREATED, summary="Share an agent with a member (or change how far)", response_model=MessageResponse)
async def assign_agent(
    agent_id: str,
    body: AssignRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Share an organization's agent at a level (use / automate / manage), or
    change the level it is shared at. Those who manage it may (core/agent_access)."""
    agent, _ = await _shared_agent(db, agent_id, current_user)
    org_id = agent.org_id

    target = (await db.execute(select(OrgMember).where(
        OrgMember.org_id == org_id, OrgMember.user_id == body.user_id))).scalar_one_or_none()
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {
            "code": "MEMBER_NOT_FOUND", "message": "User is not a member of this organization"})
    if target.role in ("owner", "admin"):
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "ALREADY_MANAGES", "message": "The owner and admins already manage every agent"})
    if cap(target.role, LEVELS[body.level]) < LEVELS[body.level]:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {
            "code": "VIEWER_USE_ONLY", "message": "A viewer can only be given use"})

    before = await _share(db, org_id, agent.id, body.user_id, body.level, shared_by=current_user.id)
    if before and LEVELS[before] >= Access.AUTOMATE > LEVELS[body.level]:
        await stop_unattended(db, body.user_id, [agent.id],
                              f"Your access to {agent.name} became {body.level}: it no longer runs unattended for you.")
    target_user = await db.get(User, body.user_id)
    name = _named(target_user)
    actor_name = _named_first(current_user)
    if before is None:
        _tell(db, body.user_id, current_user.id, f"{agent.name} was shared with you",
              f"{actor_name} shared it with you: you can {_LEVEL_WORDS[body.level]}.", agent.id)
    elif before != body.level:
        _tell(db, body.user_id, current_user.id, f"Your access to {agent.name} changed",
              f"{actor_name} changed it from {before} to {body.level}: you can {_LEVEL_WORDS[body.level]}.", agent.id)
    await record_activity(
        db, org_id=org_id, actor_id=current_user.id, event_type="agent.shared", target_type="agent",
        target_id=agent.id, target_name=agent.name,
        summary=(f"shared {agent.name} with {name} ({body.level})" if before is None
                 else f"changed {name}'s access to {agent.name} from {before} to {body.level}"),
    )
    await db.commit()
    return {"status": "success", "message": f"Shared at {body.level}"}


@router.delete("/agents/{agent_id}/assign/{user_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Stop sharing an agent with a member")
async def unassign_agent(
    agent_id: str,
    user_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    agent, _ = await _shared_agent(db, agent_id, current_user)
    assignment = (await db.execute(select(AgentAssignment).where(
        AgentAssignment.org_id == agent.org_id, AgentAssignment.agent_id == agent.id,
        AgentAssignment.user_id == user_id))).scalar_one_or_none()
    if not assignment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ASSIGNMENT_NOT_FOUND", "message": "Assignment not found"},
        )

    await db.delete(assignment)
    await stop_unattended(db, user_id, [agent.id], f"{agent.name} is no longer shared with you.")
    _tell(db, user_id, current_user.id, f"{agent.name} is no longer shared with you",
          f"{_named_first(current_user)} stopped sharing it. Your schedules, webhooks and widgets on it "
          "stopped.", agent.id)
    target_user = await db.get(User, user_id)
    name = _named(target_user)
    await record_activity(
        db, org_id=agent.org_id, actor_id=current_user.id, event_type="agent.unshared", target_type="agent",
        target_id=agent.id, target_name=agent.name, summary=f"stopped sharing {agent.name} with {name}",
    )
    await db.commit()


@router.get("/agents/{agent_id}/assignments", summary="Who an agent is shared with")
async def list_agent_assignments(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Who it is shared with, at what level and by whom — and everyone of its
    organization, to share it with (the agent's organization, whichever one is
    selected in the app). Email addresses only to its owner and admins."""
    agent, my_role = await _shared_agent(db, agent_id, current_user)
    show_email = my_role in ("owner", "admin")

    sharer = aliased(User)
    result = await db.execute(
        select(AgentAssignment, User.email, User.name, OrgMember.role, sharer.name, sharer.email)
        .join(User, AgentAssignment.user_id == User.id)
        .outerjoin(sharer, sharer.id == AgentAssignment.shared_by)
        .join(OrgMember, and_(OrgMember.org_id == AgentAssignment.org_id, OrgMember.user_id == AgentAssignment.user_id))
        .where(and_(AgentAssignment.org_id == agent.org_id, AgentAssignment.agent_id == agent.id, User.is_active == True))  # noqa: E712
        .order_by(AgentAssignment.assigned_at)
        .limit(200)
    )
    data = []
    for assignment, email, name, role, sharer_name, sharer_email in result.all():
        data.append({
            "user_id": assignment.user_id,
            "email": email if show_email else None,
            "name": name,
            "role": role,
            "level": assignment.level,
            "shared_by": _person(sharer_name, sharer_email, show_email),
            "assigned_at": assignment.assigned_at.isoformat() if assignment.assigned_at else None,
        })

    members = (await db.execute(
        select(OrgMember.user_id, OrgMember.role, User.name, User.email)
        .join(User, OrgMember.user_id == User.id)
        .where(OrgMember.org_id == agent.org_id, User.is_active == True)  # noqa: E712
        .order_by(OrgMember.joined_at.asc())
        .limit(200)
    )).all()
    return {
        "status": "success",
        "data": data,
        "members": [{"user_id": m.user_id, "role": m.role, "name": m.name,
                     "email": m.email if show_email or m.user_id == current_user.id else None} for m in members],
    }


# ── Roles ─────────────────────────────────────────────────────


@router.get("/roles", summary="Roles and what each may do")
async def list_roles(
    current_user: User = Depends(get_current_user),
) -> dict:
    """The table the server enforces (core/permissions), for the app to show as it is."""
    return {
        "status": "success",
        "data": {
            "roles": [{"name": role, "capabilities": ROLE_CAPABILITIES[role]} for role in ROLES],
            "assignable": list(ASSIGNABLE_ROLES),
            "levels": [{"name": name, "capabilities": LEVEL_CAPABILITIES[name]} for name in LEVELS],
        },
    }


@router.patch("/members/{user_id}/role", summary="Change a member's role")
async def change_member_role(
    user_id: str,
    body: RoleAssign,
    manager: tuple[User, OrgMember, Organization] = Depends(require_org_manager),
    db: AsyncSession = Depends(get_db),
) -> dict:
    current_user, actor_member, org = manager

    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "CANNOT_CHANGE_OWN_ROLE", "message": "You can't change your own role"},
        )

    result = await db.execute(
        select(OrgMember).where(and_(OrgMember.org_id == org.id, OrgMember.user_id == user_id))
    )
    member = result.scalar_one_or_none()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MEMBER_NOT_FOUND", "message": "Member not found"},
        )

    # Only on someone below you, and only to a role below yours (core/permissions).
    if not outranks(actor_member.role, member.role) or not outranks(actor_member.role, body.role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "INSUFFICIENT_ROLE", "message": "You can only change the roles of people below you, to a role below yours"},
        )

    old_role = member.role
    if old_role == body.role:
        return {"status": "success", "data": {"user_id": user_id, "role": body.role}}
    member.role = body.role
    org_agents = select(Agent.id).where(Agent.org_id == org.id)
    if body.role == "viewer":
        # A viewer only uses: what they ran unattended on its agents stops now.
        await stop_unattended(db, user_id, org_agents,
                              "Your role in the organization became viewer: viewers don't run its agents unattended.")
    elif old_role == "admin":
        # No longer managing every agent: they keep managing the ones they made.
        made = (await db.execute(select(Agent.id).where(
            Agent.org_id == org.id, Agent.user_id == user_id, Agent.is_active.is_(True)))).scalars().all()
        for agent_id in made:
            await _share(db, org.id, agent_id, user_id, "manage", shared_by=current_user.id)

    target_user = await db.get(User, user_id)
    target_name = _named(target_user)

    _tell(db, user_id, current_user.id, f"Your role in {org.name} is now {body.role}",
          f"{_named_first(current_user)} changed it from {old_role} to {body.role}. "
          "Settings → Organization shows what each role may do.")
    await record_activity(
        db, org_id=org.id, actor_id=current_user.id,
        event_type="member.role_changed", target_type="member",
        target_id=user_id, target_name=target_name,
        summary=f"changed {target_name}'s role from {old_role} to {body.role}",
    )
    await db.commit()

    logger.info("role_changed org=%s user=%s old=%s new=%s by=%s", org.id, user_id, old_role, body.role, current_user.id)

    return {
        "status": "success",
        "data": {"user_id": user_id, "role": body.role},
    }
