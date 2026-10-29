from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator


ToolNameStr = Annotated[str, Field(max_length=100, pattern=r"^[a-zA-Z0-9_.\-]+$")]


class ApprovalConfigUpdate(BaseModel):
    enabled: bool = False
    tools: list[ToolNameStr] = Field(default_factory=list, max_length=50)
    # Up to 24h: a run paused on an approval holds no worker. Runs that can't
    # pause (a multi-step agent's steps, delegation children) still wait at most 1h inline
    # (engine.MAX_INLINE_APPROVAL_WAIT_SECONDS).
    timeout_seconds: int = Field(300, ge=60, le=86400)

    @model_validator(mode="after")
    def _on_only_with_tools(self) -> "ApprovalConfigUpdate":
        # "On" with no tool asks about nothing, yet would still keep the agent
        # out of everything that runs unattended (a step, a batch, MCP / A2A).
        if not self.tools:
            self.enabled = False
        return self


class ApprovalDecision(BaseModel):
    action: Literal["approve", "reject"]
    # Rejecting an approval step: what should change. The step that is redone is given it.
    comment: str | None = Field(default=None, max_length=1000)


class ApprovalRequestOut(BaseModel):
    id: str
    # A tool call of the run — or, for a run of a multi-step agent, one of its
    # approval steps (tool_name "pipeline_approval", tool_input = {"message", "agent_name"}).
    run_id: str
    agent_id: str
    step: int
    tool_name: str
    tool_input: dict
    status: str
    decided_by: str | None
    decided_at: datetime | None
    comment: str | None = None
    timeout_seconds: int
    created_at: datetime
    # The run is of someone who may only use the agent: its managers decide.
    for_managers: bool = False
    # Whether you may decide it (set by the API).
    can_decide: bool = True
    # Whether the run is yours (only then can you open it), and, when it isn't,
    # whose it is — by name (set by the API).
    is_yours: bool = True
    requested_by: str | None = None
    # The agent whose run asks (set by the API).
    agent_name: str | None = None

    model_config = {"from_attributes": True}


class ApprovalDetailOut(ApprovalRequestOut):
    """One approval with the context needed to decide it (mobile review page)."""

    run_task: str | None = None
    run_status: str | None = None
    expires_at: datetime
