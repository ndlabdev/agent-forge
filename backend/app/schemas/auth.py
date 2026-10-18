from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field

_PASSWORD_FIELD = Field(..., min_length=8, max_length=128)

# An email address is one account whatever its letters' case: kept and looked
# up in lower case (users.email has a CHECK for it).
Email = Annotated[EmailStr, AfterValidator(str.lower)]


class RegisterRequest(BaseModel):
    email: Email
    password: str = _PASSWORD_FIELD
    name: str | None = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(..., min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str | None = Field(default=None, max_length=2048)  # optional — can come from HttpOnly cookie


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=1, max_length=2048)


class ForgotPasswordRequest(BaseModel):
    email: Email


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=1, max_length=2048)
    new_password: str = _PASSWORD_FIELD


class SetPasswordRequest(BaseModel):
    new_password: str = _PASSWORD_FIELD
    # Required when the account has 2FA enabled — see PRODUCTION_AUDIT SEC-H2.
    # Set Password is otherwise reachable for OAuth accounts where a stolen
    # access token could persist by adding a password and ignoring future
    # OAuth revocation. Requiring the TOTP for 2FA-enabled accounts closes that.
    totp_code: str | None = Field(default=None, min_length=6, max_length=6)


class TokenData(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ── 2FA ────────────────────────────────────────────────────────


class TwoFactorChallengeData(BaseModel):
    requires_2fa: bool = True
    session_token: str


class TwoFactorVerifyRequest(BaseModel):
    session_token: str = Field(..., min_length=1, max_length=2048)
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")


class TwoFactorBackupVerifyRequest(BaseModel):
    session_token: str = Field(..., min_length=1, max_length=2048)
    backup_code: str = Field(..., min_length=1, max_length=20)


class TwoFactorSetupRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)


class TwoFactorConfirmRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")


class TwoFactorDisableRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)


class TwoFactorSetupData(BaseModel):
    secret: str
    otpauth_url: str
    qr_code: str  # base64-encoded PNG


class TwoFactorBackupCodesData(BaseModel):
    backup_codes: list[str]
