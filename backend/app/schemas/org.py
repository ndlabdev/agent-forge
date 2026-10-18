from datetime import datetime

from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class OrgCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    slug: str = Field(..., min_length=2, max_length=100, pattern=r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")


class OrgOut(BaseModel):
    id: str
    name: str
    slug: str
    credits: int
    tier: str
    owner_id: str
    is_active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # Your role in it (GET /orgs/current), so the app shows what you may do.
    role: str | None = None

    model_config = {"from_attributes": True}


class OrgMemberOut(BaseModel):
    user_id: str
    email: str | None = None
    name: str | None = None
    role: str
    joined_at: datetime | None = None

    model_config = {"from_attributes": True}


class InviteRequest(BaseModel):
    email: EmailStr = Field(..., max_length=255)
    # Below your own: an admin invites members and viewers; the owner also admins.
    role: Literal["admin", "member", "viewer"] = "member"


class TransferOwnershipRequest(BaseModel):
    """Hand the organization over to one of its admins."""
    user_id: str = Field(..., min_length=1, max_length=50)
    # Typed by hand: the organization's name.
    confirmation: str = Field(..., min_length=1, max_length=200)
    # Required for an account with a password.
    password: str | None = Field(default=None, max_length=128)


class DeleteOrgRequest(BaseModel):
    """Deleting the organization, confirmed."""
    # Typed by hand: the organization's name.
    confirmation: str = Field(..., min_length=1, max_length=200)
    # Required for an account with a password.
    password: str | None = Field(default=None, max_length=128)


class DeletePreview(BaseModel):
    """What deleting the organization ends — for the owner to read first."""
    name: str
    credits: int
    tier: str
    # A paid plan still billed: deleting cancels it now (no refund of the period).
    subscription_active: bool
    members: int
    agents: int
    # What runs on its agents by itself: schedules, webhooks, widgets.
    unattended: int
    pending_invitations: int


class OrgInvitationOut(BaseModel):
    id: str
    email: str
    role: str
    invited_by: str | None = None
    # Who invited, by name (set by the API).
    invited_by_name: str | None = None
    expires_at: datetime | None = None
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class InvitationSent(OrgInvitationOut):
    """An invitation just made (or sent again): its link — shown this once,
    never stored — and whether it went out by email."""
    link: str
    emailed: bool


class InvitationForYou(BaseModel):
    """An invitation to the signed-in person (or opened by its link)."""
    id: str
    org_name: str
    role: str
    invited_by_name: str | None = None
    expires_at: datetime
    # Opened by its link: whether it is to your email address (only then can you accept it).
    for_you: bool = True


class OrgWithRoleOut(BaseModel):
    """Organization data with the user's role in it."""
    id: str
    name: str
    slug: str
    credits: int
    tier: str
    owner_id: str
    is_active: bool
    role: str
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AssignRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=64)
    # How far it is shared (core/agent_access): use, automate, manage. A viewer: use only.
    level: Literal["use", "automate", "manage"] = "use"
