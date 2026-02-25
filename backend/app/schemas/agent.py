from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    system_prompt: str = Field(min_length=1, max_length=50000)
    model_preference: str = "auto"
    tools: list[Any] = []
    max_steps: int = Field(default=10, ge=1, le=50)
    max_budget: float = Field(default=0.50, ge=0.01, le=10.0)
    is_public: bool = False


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    system_prompt: str | None = Field(default=None, min_length=1, max_length=50000)
    model_preference: str | None = None
    tools: list[Any] | None = None
    max_steps: int | None = Field(default=None, ge=1, le=50)
    max_budget: float | None = Field(default=None, ge=0.01, le=10.0)
    is_public: bool | None = None


class AgentOut(BaseModel):
    id: str
    name: str
    description: str | None
    system_prompt: str
    model_preference: str
    tools: list[Any]
    max_steps: int
    max_budget: float
    is_public: bool
    total_runs: int
    success_rate: float
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
