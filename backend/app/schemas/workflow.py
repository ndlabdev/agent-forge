from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class WorkflowStepDef(BaseModel):
    step_number: int = Field(ge=1)
    agent_id: str
    task_template: str = Field(min_length=1, max_length=10000)
    on_error: Literal["stop", "skip"] = "stop"


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    steps: list[WorkflowStepDef] = Field(min_length=1, max_length=20)


class WorkflowUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    steps: list[WorkflowStepDef] | None = Field(default=None, min_length=1, max_length=20)
    is_active: bool | None = None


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

    model_config = {"from_attributes": True}


class WorkflowRunCreate(BaseModel):
    input: str = Field(min_length=1, max_length=10000)
