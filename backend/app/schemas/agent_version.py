from datetime import datetime

from typing import Any

from pydantic import BaseModel


class AgentVersionOut(BaseModel):
    id: str
    agent_id: str
    version: int
    name: str
    description: str | None
    system_prompt: str
    model_preference: str
    tools: list[str]
    max_steps: int
    max_budget: float
    is_public: bool
    # A multi-step agent's steps at this version.
    pipeline: list[dict[str, Any]] | None = None
    # Answer format, collaboration and prompt link — None for a version saved before these were kept.
    settings: dict[str, Any] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AgentVersionSummary(BaseModel):
    version: int
    name: str
    model_preference: str
    created_at: datetime
    # The fields this version changed against the one before it; None for the oldest kept.
    changed: list[str] | None = None

    model_config = {"from_attributes": True}


class AgentVersionDiff(BaseModel):
    field: str
    old: str | int | float | bool | list | dict | None
    new: str | int | float | bool | list | dict | None
