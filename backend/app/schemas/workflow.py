from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


from app.schemas.pipeline import (  # noqa: F401 — the step definitions live with agents now
    CONDITION_OPERATORS,
    MAX_PARALLEL_BRANCHES,
    ApprovalStepDef,
    ConditionDef,
    ParallelBranch,
    PipelineStepDef as WorkflowStepDef,
    StepResearch as WorkflowStepResearch,
    validate_steps as _validate_steps,
)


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
