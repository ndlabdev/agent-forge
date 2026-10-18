from typing import Literal

from pydantic import BaseModel, Field


class RoleAssign(BaseModel):
    # Never "owner": ownership is handed over, not given (core/permissions).
    role: Literal["admin", "member", "viewer"] = Field(..., description="New role for the member")
