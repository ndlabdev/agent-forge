from datetime import datetime

from pydantic import BaseModel, EmailStr


class UserOut(BaseModel):
    id: str
    email: EmailStr
    name: str | None
    tier: str
    credits: int
    is_verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}
