from pydantic import BaseModel, EmailStr, Field

_PASSWORD_FIELD = Field(..., min_length=8, max_length=128)


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = _PASSWORD_FIELD
    name: str | None = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str | None = Field(default=None, max_length=2048)  # optional — can come from HttpOnly cookie


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=1, max_length=2048)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=1, max_length=2048)
    new_password: str = _PASSWORD_FIELD


class SetPasswordRequest(BaseModel):
    new_password: str = _PASSWORD_FIELD


class TokenData(BaseModel):
    access_token: str
    token_type: str = "bearer"
