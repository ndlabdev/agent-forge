from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field


ToolNameStr = Annotated[str, Field(max_length=100, pattern=r"^[a-zA-Z0-9_.\-]+$")]


class ApprovalConfigUpdate(BaseModel):
    enabled: bool = False
    tools: list[ToolNameStr] = Field(default_factory=list, max_length=50)
    # Up to 24h: a run paused on an approval holds no worker. Runs that can't
    # pause (workflow steps, delegation children) still wait at most 1h inline
    # (engine.MAX_INLINE_APPROVAL_WAIT_SECONDS).
    timeout_seconds: int = Field(300, ge=60, le=86400)


class ApprovalDecision(BaseModel):
    action: Literal["approve", "reject"]


class ApprovalRequestOut(BaseModel):
    id: str
    # An agent run's tool call (run_id, agent_id) or a workflow run's approval
    # step (workflow_run_id; tool_input = {"message", "workflow_id", "workflow_name"}).
    run_id: str | None
    workflow_run_id: str | None = None
    agent_id: str | None
    step: int
    tool_name: str
    tool_input: dict
    status: str
    decided_by: str | None
    decided_at: datetime | None
    timeout_seconds: int
    created_at: datetime

    model_config = {"from_attributes": True}


class ApprovalDetailOut(ApprovalRequestOut):
    """One approval with the context needed to decide it (mobile review page)."""

    agent_name: str | None = None
    run_task: str | None = None
    run_status: str | None = None
    expires_at: datetime
