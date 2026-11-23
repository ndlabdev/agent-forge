import asyncio
import hashlib
import html
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, delete, func, select, update
from sqlalchemy.orm import aliased

from app.api.deps import get_active_org, get_current_user, require_org_manager, require_org_member, require_org_owner
from app.core.database import get_db
from app.core.agent_access import LEVELS, Access, access_to, cap, org_role, stop_unattended
from app.core.permissions import ASSIGNABLE_ROLES, LEVEL_CAPABILITIES, ROLE_CAPABILITIES, ROLES, outranks
from app.utils.activity import record_activity
from app.core.rate_limit import accept_invitation_rate_limit, invite_rate_limit, org_transfer_rate_limit, org_create_rate_limit
from app.models.agent import Agent
from app.models.agent_assignment import AgentAssignment
from app.models.org_invitation import OrgInvitation
from app.models.notification import Notification
from app.models.org_member import OrgMember
from app.models.organization import Organization
from app.models.user import User
from app.schemas.role import RoleAssign
from app.schemas.guardrails import OrgGuardrailsUpdate
from app.config import get_settings
from app.utils.email import send_email
from app.utils.security import verify_password
from app.schemas.org import (
    AssignRequest,
    DeleteOrgRequest,
    InviteRequest,
    TransferOwnershipRequest,
    OrgCreate,
    OrgInvitationOut,
    OrgMemberOut,
    OrgOut,
    OrgWithRoleOut,
)
from app.schemas.responses import (
    DeletePreviewResponse,
    InvitationForYouListResponse,
    InvitationForYouResponse,
    InvitationSentResponse,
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
    await record_activity(db, org_id=org.id, actor_id=current_user.id, event_type="org.created", target_type="org",
                          target_id=org.id, target_name=org.name, summary=f"created the organization {org.name}")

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
# An invitation is to an email address, at a role chosen by whoever invites
# (below their own). Its link is sent by email and shown once to copy; only a
# hash of its token is kept (docs/ORG_PLAN.md F19). Whoever has the link and
# signs in with that address joins; so does whoever signs in with it, verified,
# from "Invitations for you".

_INVITE_DAYS = 7


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _pending():
    return and_(OrgInvitation.accepted_at.is_(None), OrgInvitation.expires_at > datetime.now(timezone.utc))


async def _send_invitation(db: AsyncSession, invitation: OrgInvitation, org: Organization, inviter: User) -> dict:
    """Give *invitation* a new token, valid for a week from now, commit, and
    send its link to its email address. Returns it as InvitationSent."""
    token = secrets.token_urlsafe(32)
    invitation.token = _token_hash(token)
    invitation.expires_at = datetime.now(timezone.utc) + timedelta(days=_INVITE_DAYS)
    await db.commit()
    await db.refresh(invitation)
    link = f"{get_settings().FRONTEND_URL}/invitations/{token}"
    who, where = html.escape(_named_first(inviter)), html.escape(org.name)
    emailed = await send_email(
        to=invitation.email,
        subject=f"{_named_first(inviter)} invited you to {org.name} on Heedpilot",
        html=(f"<h2>Join {where} on Heedpilot</h2>"
              f"<p>{who} invited you to join {where} as {html.escape(invitation.role)}.</p>"
              f'<p><a href="{html.escape(link)}">Accept the invitation</a></p>'
              f"<p>Sign in (or sign up) with this email address to accept. "
              f"The link expires in {_INVITE_DAYS} days.</p>"
              f"<p>If you weren't expecting it, you can ignore this email.</p>"),
    )
    out = OrgInvitationOut.model_validate(invitation).model_dump()
    return {**out, "invited_by_name": inviter.name, "link": link, "emailed": emailed}


@router.post("/invitations", status_code=status.HTTP_201_CREATED, summary="Invite someone by email", response_model=InvitationSentResponse)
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
    email = body.email.lower()

    member = (await db.execute(select(OrgMember.id).join(User, User.id == OrgMember.user_id).where(
        OrgMember.org_id == org.id, func.lower(User.email) == email))).scalar_one_or_none()
    if member:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "ALREADY_MEMBER", "message": "This user is already a member"})
    pending = (await db.execute(select(OrgInvitation.id).where(
        OrgInvitation.org_id == org.id, OrgInvitation.email == email, _pending()))).scalar_one_or_none()
    if pending:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "INVITE_PENDING", "message": "An invitation is already pending for this email — send it again from the list"})

    invitation = OrgInvitation(org_id=org.id, email=email, role=body.role, token=_token_hash(secrets.token_urlsafe(32)),
                               invited_by=current_user.id, expires_at=datetime.now(timezone.utc))
    db.add(invitation)
    await record_activity(
        db, org_id=org.id, actor_id=current_user.id, event_type="member.invited", target_type="invitation",
        target_id=None, target_name=body.role, summary=f"invited someone as {body.role}",
    )
    # Someone with an account at that address (verified) is also told in the app.
    invitee = (await db.execute(select(User.id).where(
        func.lower(User.email) == email, User.is_active.is_(True), User.is_verified.is_(True)))).scalar_one_or_none()
    if invitee:
        _tell(db, invitee, current_user.id, f"{_named_first(current_user)} invited you to {org.name}",
              f"As {body.role}. Accept or decline it under Settings → Organization → Invitations for you.")
    data = await _send_invitation(db, invitation, org, current_user)
    logger.info("org_invited org=%s by=%s role=%s emailed=%s", org.id, current_user.id, body.role, data["emailed"])
    return {"status": "success", "data": data}


@router.get("/invitations", summary="List pending invitations", response_model=OrgInvitationListResponse)
async def list_invitations(
    manager: tuple[User, OrgMember, Organization] = Depends(require_org_manager),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _, _, org = manager
    rows = (await db.execute(
        select(OrgInvitation, User.name).outerjoin(User, User.id == OrgInvitation.invited_by)
        .where(OrgInvitation.org_id == org.id, _pending())
        .order_by(OrgInvitation.created_at.desc()).limit(100)
    )).all()
    return {
        "status": "success",
        "data": [{**OrgInvitationOut.model_validate(i).model_dump(), "invited_by_name": name} for i, name in rows],
    }


async def _managed_invitation(db: AsyncSession, invitation_id: str, org: Organization, actor: OrgMember) -> OrgInvitation:
    """A pending invitation of *org* to a role below *actor*'s — theirs to send again or take back."""
    invitation = (await db.execute(select(OrgInvitation).where(
        OrgInvitation.id == invitation_id, OrgInvitation.org_id == org.id, _pending()))).scalar_one_or_none()
    if invitation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "INVITE_NOT_FOUND", "message": "Invitation not found or expired"})
    if not outranks(actor.role, invitation.role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ROLE_REQUIRED", "need": "owner", "message": f"Only someone above {invitation.role} can change this invitation"})
    return invitation


@router.post("/invitations/{invitation_id}/resend", summary="Send an invitation again (a new link)", response_model=InvitationSentResponse)
async def resend_invitation(
    invitation_id: str,
    manager: tuple[User, OrgMember, Organization] = Depends(require_org_manager),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(invite_rate_limit),
) -> dict:
    """A new link, valid for another week; the one sent before stops working."""
    current_user, actor, org = manager
    invitation = await _managed_invitation(db, invitation_id, org, actor)
    return {"status": "success", "data": await _send_invitation(db, invitation, org, current_user)}


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Take back an invitation")
async def revoke_invitation(
    invitation_id: str,
    manager: tuple[User, OrgMember, Organization] = Depends(require_org_manager),
    db: AsyncSession = Depends(get_db),
) -> None:
    current_user, actor, org = manager
    invitation = await _managed_invitation(db, invitation_id, org, actor)
    await db.delete(invitation)
    await record_activity(
        db, org_id=org.id, actor_id=current_user.id, event_type="member.invite_revoked", target_type="invitation",
        target_id=None, target_name=invitation.role, summary=f"took back an invitation as {invitation.role}",
    )
    await db.commit()


def _for_you(invitation: OrgInvitation, org_name: str, inviter_name: str | None, user: User) -> dict:
    return {"id": invitation.id, "org_name": org_name, "role": invitation.role, "invited_by_name": inviter_name,
            "expires_at": invitation.expires_at, "for_you": invitation.email == user.email.lower()}


def _invitations_query():
    inviter = aliased(User)
    return (select(OrgInvitation, Organization.name, inviter.name)
            .join(Organization, and_(Organization.id == OrgInvitation.org_id, Organization.is_active.is_(True)))
            .outerjoin(inviter, inviter.id == OrgInvitation.invited_by)
            .where(_pending()))


@router.get("/invitations/mine", summary="Invitations for you", response_model=InvitationForYouListResponse)
async def my_invitations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Pending invitations to your email address — once it is verified (anyone
    can sign up with an address; only its owner verifies it)."""
    if not current_user.is_verified:
        return {"status": "success", "data": []}
    rows = (await db.execute(_invitations_query().where(OrgInvitation.email == current_user.email.lower())
                             .order_by(OrgInvitation.created_at.desc()).limit(50))).all()
    return {"status": "success", "data": [_for_you(i, org, by, current_user) for i, org, by in rows]}


@router.get("/invitations/by-link/{token}", summary="What an invitation link is for", response_model=InvitationForYouResponse)
async def invitation_by_link(
    token: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(accept_invitation_rate_limit),
) -> dict:
    row = (await db.execute(_invitations_query().where(OrgInvitation.token == _token_hash(token)))).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "INVITE_NOT_FOUND", "message": "Invitation not found or expired"})
    invitation, org, by = row
    return {"status": "success", "data": _for_you(invitation, org, by, current_user)}


async def _join(db: AsyncSession, invitation: OrgInvitation, user: User) -> None:
    """*user* joins by *invitation* (to their email address)."""
    if invitation.email != user.email.lower():
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "EMAIL_MISMATCH",
            "message": "This invitation is to another email address — sign in with that one to accept it"})
    already = (await db.execute(select(OrgMember.id).where(
        OrgMember.org_id == invitation.org_id, OrgMember.user_id == user.id))).scalar_one_or_none()
    if already:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "ALREADY_MEMBER", "message": "You are already a member of this organization"})
    # One acceptance: a second at the same moment finds it accepted.
    accepted = (await db.execute(update(OrgInvitation).where(OrgInvitation.id == invitation.id, _pending())
                                 .values(accepted_at=datetime.now(timezone.utc)).returning(OrgInvitation.id))).scalar_one_or_none()
    if accepted is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "INVITE_NOT_FOUND", "message": "Invitation not found or expired"})
    db.add(OrgMember(org_id=invitation.org_id, user_id=user.id, role=invitation.role,
                     invited_at=invitation.created_at, joined_at=datetime.now(timezone.utc)))
    user.active_org_id = invitation.org_id  # see the organization you just joined
    await record_activity(
        db, org_id=invitation.org_id, actor_id=user.id, event_type="member.joined", target_type="member",
        target_id=user.id, target_name=_named(user), summary=f"{_named_first(user)} joined as {invitation.role}",
    )
    await db.commit()


@router.post("/invitations/{token}/accept", summary="Accept an invitation by its link", response_model=MessageResponse)
async def accept_invitation(
    token: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(accept_invitation_rate_limit),
) -> dict:
    invitation = (await db.execute(select(OrgInvitation).where(
        OrgInvitation.token == _token_hash(token), _pending()))).scalar_one_or_none()
    if not invitation:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "INVITE_NOT_FOUND", "message": "Invitation not found or expired"})
    await _join(db, invitation, current_user)
    return {"status": "success", "message": "You have joined the organization"}


async def _mine(db: AsyncSession, invitation_id: str, user: User) -> OrgInvitation:
    invitation = (await db.execute(select(OrgInvitation).where(
        OrgInvitation.id == invitation_id, OrgInvitation.email == user.email.lower(), _pending()))).scalar_one_or_none()
    if invitation is None or not user.is_verified:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "INVITE_NOT_FOUND", "message": "Invitation not found or expired"})
    return invitation


@router.post("/invitations/mine/{invitation_id}/accept", summary="Accept an invitation for you", response_model=MessageResponse)
async def accept_my_invitation(
    invitation_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(accept_invitation_rate_limit),
) -> dict:
    await _join(db, await _mine(db, invitation_id, current_user), current_user)
    return {"status": "success", "message": "You have joined the organization"}


@router.delete("/invitations/mine/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Decline an invitation for you")
async def decline_my_invitation(
    invitation_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    invitation = await _mine(db, invitation_id, current_user)
    await db.delete(invitation)
    await record_activity(
        db, org_id=invitation.org_id, actor_id=current_user.id, event_type="member.invite_declined",
        target_type="invitation", target_id=None, target_name=invitation.role,
        summary=f"{_named_first(current_user)} declined an invitation as {invitation.role}",
    )
    await db.commit()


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
            detail={"code": "OWNER_CANNOT_LEAVE", "message": "The owner can't leave: hand the organization over to an admin first (Transfer ownership), or delete it."},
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
    await record_activity(db, org_id=org.id, actor_id=current_user.id, event_type="member.left", target_type="member",
                          target_id=current_user.id, target_name=_named(current_user),
                          summary=f"{_named_first(current_user)} left the organization")

    # Clear active org
    current_user.active_org_id = None

    await db.commit()

    return {"status": "success", "message": "You have left the organization"}


# ── Delete org ───────────────────────────────────────────────


async def _confirm(user: User, org: Organization, confirmation: str, password: str | None) -> None:
    """What only its owner does, and can't undo, is confirmed: its name typed
    by hand, and the password of an account that has one."""
    if confirmation.strip() != org.name:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {
            "code": "CONFIRMATION_MISMATCH", "message": "Type the organization's name exactly to confirm"})
    if user.password_hash:
        if not password or not await asyncio.to_thread(verify_password, password, user.password_hash):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "INVALID_PASSWORD", "message": "Password is incorrect"})


@router.post("/transfer", summary="Hand the organization over to one of its admins", response_model=MessageResponse)
async def transfer_ownership(
    body: TransferOwnershipRequest,
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(org_transfer_rate_limit),
) -> dict:
    """The owner hands the organization over (docs/ORG_PLAN.md F21): to one of
    its admins — someone trusted with it already — who becomes its owner (its
    billing, its deletion); the one who handed it over stays, as an admin.
    Confirmed by typing its name, and the password of an account that has one."""
    current_user, _, org = owner_data
    await _confirm(current_user, org, body.confirmation, body.password)

    # One hand-over at a time, by its owner of the moment.
    locked = (await db.execute(select(Organization).where(
        Organization.id == org.id, Organization.is_active.is_(True)).with_for_update())).scalar_one_or_none()
    if locked is None or locked.owner_id != current_user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "NOT_OWNER", "message": "Only the organization owner can perform this action"})
    target = (await db.execute(select(OrgMember, User).join(User, User.id == OrgMember.user_id).where(
        OrgMember.org_id == org.id, OrgMember.user_id == body.user_id, User.is_active.is_(True)))).one_or_none()
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "MEMBER_NOT_FOUND", "message": "User is not a member of this organization"})
    member, new_owner = target
    if member.role != "admin":
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "ADMIN_REQUIRED", "message": "Hand it over to an admin: make them an admin first"})

    me = (await db.execute(select(OrgMember).where(
        OrgMember.org_id == org.id, OrgMember.user_id == current_user.id))).scalar_one()
    locked.owner_id, member.role, me.role = new_owner.id, "owner", "admin"
    _tell(db, new_owner.id, current_user.id, f"You now own {org.name}",
          f"{_named_first(current_user)} handed it over to you: its billing and its deletion are yours. "
          "They stay in it as an admin.")
    await record_activity(
        db, org_id=org.id, actor_id=current_user.id, event_type="org.ownership_transferred", target_type="member",
        target_id=new_owner.id, target_name=_named(new_owner),
        summary=f"handed the organization over to {_named(new_owner)}",
    )
    from app.utils.audit import record_audit
    await record_audit(db, current_user.id, "org_ownership_transferred", details=f"org={org.id} to={new_owner.id}")
    await db.commit()
    logger.info("org_ownership_transferred org=%s from=%s to=%s", org.id, current_user.id, new_owner.id)

    # Its invoices go to its new owner. (Its billing works without: logged if Stripe can't be told.)
    if locked.stripe_customer_id and get_settings().STRIPE_SECRET_KEY:
        import stripe
        try:
            await asyncio.to_thread(stripe.Customer.modify, locked.stripe_customer_id,
                                    api_key=get_settings().STRIPE_SECRET_KEY, email=new_owner.email,
                                    metadata={"org_id": org.id, "owner_id": new_owner.id})
        except stripe.StripeError as exc:
            logger.warning("org_transfer_stripe_email_failed org=%s error=%s", org.id, type(exc).__name__)
    return {"status": "success", "message": f"{_named_first(new_owner)} now owns {org.name}"}


_BILLED = ("active", "trialing", "past_due")  # billing._ENTITLED_SUB_STATUSES


async def _unattended_on(db: AsyncSession, agent_ids) -> int:
    from app.models.agent_schedule import AgentSchedule
    from app.models.agent_webhook import AgentWebhook
    from app.models.agent_widget import AgentWidget
    total = 0
    for model in (AgentSchedule, AgentWebhook, AgentWidget):
        total += (await db.execute(select(func.count()).select_from(model).where(
            model.is_active.is_(True), model.agent_id.in_(agent_ids)))).scalar() or 0
    return total


@router.get("/delete-preview", summary="What deleting the organization ends", response_model=DeletePreviewResponse)
async def delete_preview(
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """For its owner to read before deleting it (docs/ORG_PLAN.md F22)."""
    _, _, org = owner_data
    agents = select(Agent.id).where(Agent.org_id == org.id, Agent.is_active.is_(True))

    async def count(query) -> int:
        return (await db.execute(select(func.count()).select_from(query.subquery()))).scalar() or 0
    return {"status": "success", "data": {
        "name": org.name, "credits": org.credits, "tier": org.tier,
        "subscription_active": bool(org.stripe_subscription_id) and org.subscription_status in _BILLED,
        "members": await count(select(OrgMember.id).where(OrgMember.org_id == org.id)),
        "agents": await count(agents),
        "unattended": await _unattended_on(db, agents),
        "pending_invitations": await count(select(OrgInvitation.id).where(OrgInvitation.org_id == org.id, _pending())),
    }}


async def _cancel_subscription(org: Organization) -> None:
    """Stop billing the organization now. Deleting it doesn't go on while it
    still would be: if Stripe can't be told, nothing is deleted."""
    if not (org.stripe_subscription_id and org.subscription_status in _BILLED):
        return
    key = get_settings().STRIPE_SECRET_KEY
    if not key:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, {
            "code": "BILLING_UNAVAILABLE", "message": "Its subscription can't be cancelled right now: nothing was deleted. Try again later."})
    import stripe
    failed = HTTPException(status.HTTP_502_BAD_GATEWAY, {
        "code": "BILLING_CANCEL_FAILED", "message": "Its subscription couldn't be cancelled: nothing was deleted. Try again."})
    try:
        await asyncio.to_thread(stripe.Subscription.cancel, org.stripe_subscription_id, api_key=key)
    except stripe.InvalidRequestError as exc:
        # Already cancelled (a delete that cancelled it but didn't finish), or gone: nothing left to stop.
        if getattr(exc, "code", None) != "resource_missing":
            try:
                live = await asyncio.to_thread(stripe.Subscription.retrieve, org.stripe_subscription_id, api_key=key)
            except stripe.StripeError:
                raise failed
            if live.status != "canceled":
                raise failed
    except stripe.StripeError:
        raise failed
    org.subscription_status = "canceled"
    logger.info("org_subscription_cancelled org=%s", org.id)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT, summary="Delete organization (soft delete)")
async def delete_org(
    body: DeleteOrgRequest,
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(org_transfer_rate_limit),
) -> None:
    """Its owner deletes it (docs/ORG_PLAN.md F22), confirmed like a hand-over:
    its subscription is cancelled first; its agents stop, and what ran them by
    itself; everyone leaves it and is told. Its remaining credits go with it —
    the delete preview says how many."""
    current_user, _, org = owner_data
    await _confirm(current_user, org, body.confirmation, body.password)
    locked = (await db.execute(select(Organization).where(
        Organization.id == org.id, Organization.is_active.is_(True)).with_for_update())).scalar_one_or_none()
    if locked is None or locked.owner_id != current_user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "NOT_OWNER", "message": "Only the organization owner can perform this action"})
    await _cancel_subscription(locked)

    agents = select(Agent.id).where(Agent.org_id == org.id)
    await stop_unattended(db, None, agents, f"{org.name} was deleted.")
    await db.execute(update(Agent).where(Agent.org_id == org.id).values(is_active=False))

    member_ids = (await db.execute(select(OrgMember.user_id).where(OrgMember.org_id == org.id))).scalars().all()
    if member_ids:
        await db.execute(update(User).where(User.id.in_(member_ids), User.active_org_id == org.id)
                         .values(active_org_id=None))
    for member_id in member_ids:
        _tell(db, member_id, current_user.id, f"{org.name} was deleted",
              f"{_named_first(current_user)} deleted it: its agents, secrets and tools are gone, "
              "and what ran its agents by itself stopped. Your own agents are as they were.")
    await db.execute(delete(OrgInvitation).where(OrgInvitation.org_id == org.id, OrgInvitation.accepted_at.is_(None)))
    await db.execute(delete(AgentAssignment).where(AgentAssignment.org_id == org.id))
    await db.execute(delete(OrgMember).where(OrgMember.org_id == org.id))

    credits = locked.credits
    locked.is_active = False
    from app.utils.audit import record_audit
    await record_audit(db, current_user.id, "org_deleted",
                       details=f"org={org.id} credits_left={credits} subscription={locked.subscription_status}")
    await db.commit()
    logger.info("org_deleted org=%s by=%s credits_left=%s", org.id, current_user.id, credits)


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
    """_named, to begin a sentence with (a name is left as its person wrote it)."""
    return (user.name if user else None) or "A member"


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


# ── Usage ────────────────────────────────────────────────────


@router.get("/usage", summary="What the organization's credits went on")
async def org_usage(
    days: int = Query(default=30, ge=1, le=365),
    membership: tuple[User, OrgMember, Organization] = Depends(require_org_member),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """By person and by agent (docs/ORG_PLAN.md §7.4 A): its owner and admins
    see everyone's, anyone else their own; email addresses only to its owner
    and admins. The numbers are credit_transactions' (core/org_usage)."""
    from app.core import org_usage as usage_of
    current_user, me, org = membership
    everyone = me.role in ("owner", "admin")
    # Anyone else: only their own transactions are counted — and only their own email shows.
    data = await usage_of.usage(db, org.id, days, None if everyone else current_user.id)
    data.update(everyone=everyone, balance=org.credits)
    return {"status": "success", "data": data}


# ── Guardrails minimum (docs/GUARDRAILS_PLAN.md G4) ─────────────


@router.get("/guardrails", summary="The organization's minimum guardrails")
async def get_org_guardrails(
    membership: tuple[User, OrgMember, Organization] = Depends(require_org_member),
) -> dict:
    """What every run of the organization's agents keeps at least — anyone in
    it may see it (their agents' settings say so); its owner and admins change it."""
    from app.core import guardrails
    _, me, org = membership
    return {"status": "success", "data": {
        "floor": guardrails.normalize(org.guardrails_floor) if org.guardrails_floor else None,
        "can_edit": me.role in ("owner", "admin"),
    }}


@router.put("/guardrails", summary="Set the organization's minimum guardrails")
async def set_org_guardrails(
    body: OrgGuardrailsUpdate,
    membership: tuple[User, OrgMember, Organization] = Depends(require_org_manager),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Its owner or an admin; `floor: null` removes it. A security event: in the
    audit log and the organization's activity."""
    from app.core import guardrails
    from app.utils.audit import record_audit
    current_user, _, org = membership
    org = (await db.execute(select(Organization).where(Organization.id == org.id).with_for_update())).scalar_one()
    org.guardrails_floor = body.floor.model_dump() if body.floor is not None else None
    summary = guardrails.summary(org.guardrails_floor) if org.guardrails_floor else "none"
    await record_audit(db, current_user.id, "org_guardrails_updated", details=f"org={org.id} {summary}")
    await record_activity(db, org_id=org.id, actor_id=current_user.id, event_type="org.guardrails_updated",
                          target_type="organization", target_id=org.id, target_name=org.name,
                          summary="changed the organization's minimum guardrails" if org.guardrails_floor
                          else "removed the organization's minimum guardrails")
    await db.commit()
    return {"status": "success", "data": {
        "floor": guardrails.normalize(org.guardrails_floor) if org.guardrails_floor else None, "can_edit": True}}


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
