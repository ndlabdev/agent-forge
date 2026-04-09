from typing import Literal

from pydantic import BaseModel, Field


class RoleAssign(BaseModel):
    role: Literal["admin", "editor", "viewer"] = Field(..., description="New role for the member")


class RoleInfo(BaseModel):
    name: str
    permissions: list[str]
