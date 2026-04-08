from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field


ToolNameStr = Annotated[str, Field(max_length=100, pattern=r"^[a-zA-Z0-9_.\-]+$")]


class ApprovalConfigUpdate(BaseModel):
    enabled: bool = False
    tools: list[ToolNameStr] = Field(default_factory=list, max_length=50)
    timeout_seconds: int = Field(300, ge=60, le=3600)


class ApprovalDecision(BaseModel):
    action: Literal["approve", "reject"]


class ApprovalRequestOut(BaseModel):
    id: str
    run_id: str
    agent_id: str
    step: int
    tool_name: str
    tool_input: dict
    status: str
    decided_by: str | None
    decided_at: datetime | None
    timeout_seconds: int
    created_at: datetime

    model_config = {"from_attributes": True}
