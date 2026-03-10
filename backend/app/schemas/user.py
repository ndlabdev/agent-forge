from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class UserUpdate(BaseModel):
    name: str | None = Field(None, max_length=100)
    email_notifications: bool | None = None
    email_digest: str | None = Field(None, pattern=r"^(off|daily|weekly)$")


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)


class DeleteAccountRequest(BaseModel):
    password: str | None = Field(None, description="Required for password-based accounts")
    confirmation: str = Field(..., pattern=r"^DELETE$", description="Must be 'DELETE'")


class UserOut(BaseModel):
    id: str
    email: EmailStr
    name: str | None
    tier: str
    credits: int
    active_org_id: str | None = None
    email_notifications: bool
    email_digest: str
    is_verified: bool
    is_admin: bool = False
    oauth_provider: str | None = None
    avatar_url: str | None = None
    last_login_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
