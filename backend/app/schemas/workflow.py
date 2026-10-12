from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


CONDITION_OPERATORS = (
    "contains",
    "not_contains",
    "equals",
    "not_equals",
    "regex_match",
    "is_empty",
    "is_not_empty",
)


# Max agents that may run concurrently in a single parallel step. Bounds the
# fan-out's concurrent DB connections + LLM calls and keeps wall-clock small.
MAX_PARALLEL_BRANCHES = 5


class ParallelBranch(BaseModel):
    agent_id: str = Field(min_length=1, max_length=64)
    task_template: str = Field(min_length=1, max_length=10000)


class ConditionDef(BaseModel):
    source: str = Field(min_length=1, max_length=1000)
    operator: Literal[
        "contains",
        "not_contains",
        "equals",
        "not_equals",
        "regex_match",
        "is_empty",
        "is_not_empty",
    ]
    value: str = Field(default="", max_length=1000)
    then_step: int = Field(ge=1)
    else_step: int = Field(ge=1)


class WorkflowStepResearch(BaseModel):
    """Run this agent step as Deep Research: the step's result is the report."""

    depth: Literal["quick", "standard", "deep"] = "quick"


class ApprovalStepDef(BaseModel):
    """Pause the workflow until a person approves or rejects (checkpointed
    workflow engine only)."""

    message_template: str = Field(min_length=1, max_length=2000)
    timeout_seconds: int = Field(default=3600, ge=60, le=86400)
    # Where a rejection continues; omitted → the workflow stops. A request
    # nobody answers in time always stops it.
    on_reject_step: int | None = Field(default=None, ge=1)


class WorkflowStepDef(BaseModel):
    step_number: int = Field(ge=1)
    step_type: Literal["agent", "condition", "parallel", "approval"] = "agent"
    # Agent fields
    agent_id: str | None = None
    task_template: str | None = Field(default=None, max_length=10000)
    on_error: Literal["stop", "skip"] = "stop"
    research: WorkflowStepResearch | None = None
    # Condition fields
    condition: ConditionDef | None = None
    # Parallel fields
    branches: list[ParallelBranch] | None = Field(default=None, max_length=MAX_PARALLEL_BRANCHES)
    # Approval fields
    approval: ApprovalStepDef | None = None

    @model_validator(mode="after")
    def validate_step_fields(self):
        if self.step_type == "agent":
            if not self.agent_id or not self.task_template:
                raise ValueError("agent_id and task_template are required for agent steps")
        elif self.research is not None:
            raise ValueError("research applies to agent steps only")
        elif self.step_type == "condition":
            if not self.condition:
                raise ValueError("condition is required for condition steps")
        elif self.step_type == "parallel":
            if not self.branches or len(self.branches) < 2:
                raise ValueError("parallel steps require at least 2 branches")
        elif self.step_type == "approval":
            if not self.approval:
                raise ValueError("approval is required for approval steps")
        return self


def _validate_steps(steps: list[WorkflowStepDef]) -> list[WorkflowStepDef]:
    """Validate step references: condition then_step/else_step and approval
    on_reject_step must point to existing steps, and the last step cannot be a condition."""
    step_numbers = {s.step_number for s in steps}
    for s in steps:
        if s.step_type == "condition" and s.condition:
            if s.condition.then_step not in step_numbers:
                raise ValueError(f"then_step {s.condition.then_step} references non-existent step")
            if s.condition.else_step not in step_numbers:
                raise ValueError(f"else_step {s.condition.else_step} references non-existent step")
        if s.step_type == "approval" and s.approval and s.approval.on_reject_step is not None:
            if s.approval.on_reject_step not in step_numbers:
                raise ValueError(f"on_reject_step {s.approval.on_reject_step} references non-existent step")
    if steps and steps[-1].step_type == "condition":
        raise ValueError("Last step cannot be a condition")
    return steps


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    steps: list[WorkflowStepDef] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_step_refs(self):
        _validate_steps(self.steps)
        return self


class WorkflowUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    steps: list[WorkflowStepDef] | None = Field(default=None, min_length=1, max_length=20)
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_step_refs(self):
        if self.steps:
            _validate_steps(self.steps)
        return self


class WorkflowOut(BaseModel):
    id: str
    name: str
    description: str | None
    steps: list[dict[str, Any]]
    is_active: bool
    total_runs: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class WorkflowRunOut(BaseModel):
    id: str
    workflow_id: str
    workflow_name: str | None = None
    input: str
    status: str
    current_step: int
    total_steps: int
    result: str | None
    error_message: str | None
    total_credits_used: int
    total_cost: float
    duration_ms: int | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    # Run detail only: the runs of its steps, oldest first (each with its
    # workflow_step), and the steps this run follows (with agent names).
    child_runs: list[dict[str, Any]] | None = None
    step_defs: list[dict[str, Any]] | None = None

    model_config = {"from_attributes": True}


class WorkflowRunCreate(BaseModel):
    input: str = Field(min_length=1, max_length=10000)
