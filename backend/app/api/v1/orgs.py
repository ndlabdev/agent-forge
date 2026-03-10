import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, select

from app.api.deps import get_current_user, get_user_org, require_org_owner
from app.core.database import get_db
from app.core.rate_limit import accept_invitation_rate_limit, invite_rate_limit
from app.models.agent import Agent
from app.models.agent_assignment import AgentAssignment
from app.models.org_invitation import OrgInvitation
from app.models.org_member import OrgMember
from app.models.organization import Organization
from app.models.user import User
from app.schemas.org import AssignRequest, InviteRequest, OrgCreate, OrgInvitationOut, OrgMemberOut, OrgOut
from app.schemas.responses import (
    MessageResponse,
    OrgInvitationListResponse,
    OrgMemberListResponse,
    OrgResponse,
    SuccessResponse,
)

router = APIRouter()


# ── Create org ────────────────────────────────────────────────


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create an organization", response_model=OrgResponse)
async def create_org(
    body: OrgCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Max 1 org per user
    existing = await get_user_org(current_user.id, db)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "ALREADY_IN_ORG", "message": "You are already in an organization"},
        )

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
        tier="business",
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
    await db.commit()
    await db.refresh(org)

    return {"status": "success", "data": OrgOut.model_validate(org).model_dump()}


# ── Get current org ──────────────────────────────────────────


@router.get("/current", summary="Get user's current organization", response_model=OrgResponse)
async def get_current_org(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_data = await get_user_org(current_user.id, db)
    if not org_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_IN_ORG", "message": "You are not in an organization"},
        )
    _, org = org_data
    return {"status": "success", "data": OrgOut.model_validate(org).model_dump()}


# ── Invitations ──────────────────────────────────────────────


@router.post("/invitations", status_code=status.HTTP_201_CREATED, summary="Invite a member by email", response_model=MessageResponse)
async def invite_member(
    body: InviteRequest,
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(invite_rate_limit),
) -> dict:
    current_user, _, org = owner_data

    # Check if email is already a member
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
    # Check user not already in an org
    existing = await get_user_org(current_user.id, db)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "ALREADY_IN_ORG", "message": "You are already in an organization"},
        )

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

    invitation.accepted_at = datetime.now(timezone.utc)

    member = OrgMember(
        org_id=invitation.org_id,
        user_id=current_user.id,
        role=invitation.role,
        invited_at=invitation.created_at,
        joined_at=datetime.now(timezone.utc),
    )
    db.add(member)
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
    from sqlalchemy import delete
    await db.execute(
        delete(AgentAssignment).where(
            and_(AgentAssignment.org_id == org.id, AgentAssignment.user_id == user_id)
        )
    )
    await db.delete(member)
    await db.commit()


# ── Leave org ────────────────────────────────────────────────


@router.post("/leave", summary="Leave the organization", response_model=MessageResponse)
async def leave_org(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_data = await get_user_org(current_user.id, db)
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

    from sqlalchemy import delete
    await db.execute(
        delete(AgentAssignment).where(
            and_(AgentAssignment.org_id == org.id, AgentAssignment.user_id == current_user.id)
        )
    )
    await db.delete(member)
    await db.commit()

    return {"status": "success", "message": "You have left the organization"}


# ── Delete org ───────────────────────────────────────────────


@router.delete("", status_code=status.HTTP_204_NO_CONTENT, summary="Delete organization (soft delete)")
async def delete_org(
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
) -> None:
    _, _, org = owner_data

    # Deactivate all org agents
    from sqlalchemy import update
    await db.execute(
        update(Agent).where(Agent.org_id == org.id).values(is_active=False)
    )

    # Remove all members
    from sqlalchemy import delete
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
    _, _, org = owner_data

    # Verify agent belongs to org
    agent_result = await db.execute(
        select(Agent).where(and_(Agent.id == agent_id, Agent.org_id == org.id, Agent.is_active == True))  # noqa: E712
    )
    if not agent_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Org agent not found"},
        )

    # Verify target user is a member
    member_result = await db.execute(
        select(OrgMember).where(and_(OrgMember.org_id == org.id, OrgMember.user_id == body.user_id))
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
