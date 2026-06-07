from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.schemas.auth import _PASSWORD_FIELD


class UserUpdate(BaseModel):
    name: str | None = Field(None, max_length=100)
    email_notifications: bool | None = None
    email_digest: str | None = Field(None, pattern=r"^(off|daily|weekly)$")
    email_report_frequency: str | None = Field(None, pattern=r"^(off|weekly|monthly)$")


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = _PASSWORD_FIELD


class DeleteAccountRequest(BaseModel):
    password: str | None = Field(None, max_length=128, description="Required for password-based accounts")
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
    email_report_frequency: str = "off"
    is_verified: bool
    is_admin: bool = False
    has_password: bool = True
    totp_enabled: bool = False
    oauth_provider: str | None = None
    oauth_providers: list[str] = []
    avatar_url: str | None = None
    last_login_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
