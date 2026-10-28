from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.auth import _PASSWORD_FIELD


class UserUpdate(BaseModel):
    name: str | None = Field(None, max_length=100)
    email_notifications: bool | None = None
    email_digest: str | None = Field(None, pattern=r"^(off|daily|weekly)$")
    email_report_frequency: str | None = Field(None, pattern=r"^(off|weekly|monthly)$")
    # How you show on public pages (Gallery listings, reviews); "" goes back to the default.
    public_name: str | None = Field(None, max_length=60)
    # IANA time zone ("Asia/Ho_Chi_Minh"): digests and reports go out at 9:00 in it.
    timezone: str | None = Field(None, min_length=1, max_length=64)

    @field_validator("timezone")
    @classmethod
    def timezone_ok(cls, v: str | None) -> str | None:
        if v is None:
            return None
        from zoneinfo import ZoneInfo
        try:
            ZoneInfo(v)
        except (ValueError, LookupError):  # ZoneInfoNotFoundError is a KeyError
            raise ValueError("an IANA time zone, like Asia/Ho_Chi_Minh") from None
        return v

    @field_validator("public_name")
    @classmethod
    def public_name_ok(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = " ".join(v.split())
        if not v:
            return ""
        if len(v) < 2:
            raise ValueError("a public name has at least 2 characters")
        if any(word in v.lower() for word in ("heedpilot", "official", "admin", "support team")):
            raise ValueError("a public name can't look like Heedpilot or its staff")
        from app.core.guardrails import find_pii
        if find_pii(v, ("email", "phone", "secret")):
            raise ValueError("a public name can't contain an e-mail address, phone number or key")
        return v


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
    public_name: str | None = None
    # What public pages show: the public name, or the default (first name, last initial).
    shown_as: str = ""
    tier: str
    credits: int
    active_org_id: str | None = None
    email_notifications: bool
    email_digest: str
    email_report_frequency: str = "off"
    timezone: str | None = None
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
