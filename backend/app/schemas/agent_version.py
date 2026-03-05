from datetime import datetime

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
    created_at: datetime

    model_config = {"from_attributes": True}


class AgentVersionSummary(BaseModel):
    version: int
    name: str
    model_preference: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AgentVersionDiff(BaseModel):
    field: str
    old: str | int | float | bool | list | None
    new: str | int | float | bool | list | None
