import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, delete, select, update

from app.api.deps import get_active_org, get_current_user, require_org_owner, require_org_permission
from app.core.database import get_db
from app.core.permissions import ROLE_PERMISSIONS, ALL_PERMISSIONS, can_manage_role
from app.utils.activity import record_activity
from app.core.rate_limit import accept_invitation_rate_limit, invite_rate_limit, org_create_rate_limit
from app.models.agent import Agent
from app.models.agent_assignment import AgentAssignment
from app.models.org_invitation import OrgInvitation
from app.models.org_member import OrgMember
from app.models.organization import Organization
from app.models.user import User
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
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(invite_rate_limit),
) -> dict:
    current_user, _, org = owner_data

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
        role="member",
        token=secrets.token_urlsafe(48),
        invited_by=current_user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(invitation)
    await db.commit()

    return {"status": "success", "message": "Invitation sent"}


@router.get("/invitations", summary="List pending invitations", response_model=OrgInvitationListResponse)
async def list_invitations(
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _, _, org = owner_data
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
        target_id=current_user.id, target_name=current_user.name or current_user.email,
        summary=f"{current_user.name or current_user.email} joined the organization",
    )
    await db.commit()

    return {"status": "success", "message": "You have joined the organization"}


# ── Members ──────────────────────────────────────────────────


@router.get("/members", summary="List organization members", response_model=OrgMemberListResponse)
async def list_members(
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _, _, org = owner_data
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
            email=email,
            name=name,
            role=member.role,
            joined_at=member.joined_at,
        ).model_dump()
        data.append(d)

    return {"status": "success", "data": data}


@router.delete("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove a member")
async def remove_member(
    user_id: str,
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
) -> None:
    current_user, _, org = owner_data

    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "CANNOT_REMOVE_SELF", "message": "Owner cannot remove themselves. Delete the org instead."},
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
    removed_name = (removed_user.name or removed_user.email) if removed_user else "Unknown"

    await db.delete(member)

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


# ── Agent assignments ────────────────────────────────────────


@router.post("/agents/{agent_id}/assign", status_code=status.HTTP_201_CREATED, summary="Assign org agent to member", response_model=MessageResponse)
async def assign_agent(
    agent_id: str,
    body: AssignRequest,
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
) -> dict:
    current_user, _, org = owner_data

    # Verify agent belongs to org owner
    agent_result = await db.execute(
        select(Agent).where(
            and_(
                Agent.id == agent_id,
                Agent.user_id == current_user.id,
                Agent.is_active == True,  # noqa: E712
            )
        )
    )
    if not agent_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found"},
        )

    # Verify target user is a member (not the owner themselves)
    member_result = await db.execute(
        select(OrgMember).where(
            and_(OrgMember.org_id == org.id, OrgMember.user_id == body.user_id, OrgMember.role != "owner")
        )
    )
    if not member_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MEMBER_NOT_FOUND", "message": "User is not a member of this organization"},
        )

    # Check if already assigned
    existing = await db.execute(
        select(AgentAssignment.id).where(
            and_(AgentAssignment.org_id == org.id, AgentAssignment.agent_id == agent_id, AgentAssignment.user_id == body.user_id)
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "ALREADY_ASSIGNED", "message": "Agent is already assigned to this member"},
        )

    assignment = AgentAssignment(
        org_id=org.id,
        agent_id=agent_id,
        user_id=body.user_id,
    )
    db.add(assignment)
    await db.commit()

    return {"status": "success", "message": "Agent assigned to member"}


@router.delete("/agents/{agent_id}/assign/{user_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Unassign agent from member")
async def unassign_agent(
    agent_id: str,
    user_id: str,
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
) -> None:
    _, _, org = owner_data

    result = await db.execute(
        select(AgentAssignment).where(
            and_(AgentAssignment.org_id == org.id, AgentAssignment.agent_id == agent_id, AgentAssignment.user_id == user_id)
        )
    )
    assignment = result.scalar_one_or_none()
    if not assignment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ASSIGNMENT_NOT_FOUND", "message": "Assignment not found"},
        )

    await db.delete(assignment)
    await db.commit()


@router.get("/agents/{agent_id}/assignments", summary="List assignments for an org agent")
async def list_agent_assignments(
    agent_id: str,
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _, _, org = owner_data

    result = await db.execute(
        select(AgentAssignment, User.email, User.name)
        .join(User, AgentAssignment.user_id == User.id)
        .where(and_(AgentAssignment.org_id == org.id, AgentAssignment.agent_id == agent_id, User.is_active == True))  # noqa: E712
        .limit(100)
    )
    rows = result.all()
    data = []
    for assignment, email, name in rows:
        data.append({
            "user_id": assignment.user_id,
            "email": email,
            "name": name,
            "assigned_at": assignment.assigned_at.isoformat() if assignment.assigned_at else None,
        })

    return {"status": "success", "data": data}


# ── Role Management ───────────────────────────────────────────

from app.schemas.role import RoleAssign, RoleInfo

logger = logging.getLogger(__name__)


@router.get("/roles", summary="List available roles and permissions")
async def list_roles(
    current_user: User = Depends(get_current_user),
) -> dict:
    roles = [
        RoleInfo(
            name=role,
            permissions=sorted(ROLE_PERMISSIONS.get(role, frozenset())),
        ).model_dump()
        for role in ["owner", "admin", "editor", "viewer"]
    ]
    return {
        "status": "success",
        "data": {
            "roles": roles,
            "all_permissions": sorted(ALL_PERMISSIONS),
        },
    }


@router.patch("/members/{user_id}/role", summary="Change a member's role")
async def change_member_role(
    user_id: str,
    body: RoleAssign,
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
) -> dict:
    current_user, actor_member, org = owner_data

    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "CANNOT_CHANGE_OWN_ROLE", "message": "Owner cannot change their own role"},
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

    if not can_manage_role(actor_member.role, member.role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "INSUFFICIENT_ROLE", "message": "You cannot manage this member's role"},
        )

    old_role = member.role
    member.role = body.role

    target_user = await db.get(User, user_id)
    target_name = (target_user.name or target_user.email) if target_user else "Unknown"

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
