from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ValidModel = Literal[
    "auto",
    # Anthropic
    "claude-haiku-4-5-20251001",
    "claude-sonnet-4-6",
    "claude-opus-4-6",
    # OpenAI
    "gpt-4o-mini",
    "gpt-4o",
    "o3",
    # Google
    "gemini-2.0-flash",
    "gemini-2.5-pro",
]

ValidTool = Literal[
    "web_search",
    "web_scrape",
    "http_request",
    "email_send",
    "file_create",
    "calculator",
    "json_transform",
    "regex_tool",
    "slack_notify",
]


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    system_prompt: str = Field(min_length=1, max_length=50000)
    model_preference: ValidModel = "auto"
    tools: list[ValidTool] = []
    max_steps: int = Field(default=10, ge=1, le=50)
    max_budget: float = Field(default=0.50, ge=0.01, le=10.0)
    is_public: bool = False


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    system_prompt: str | None = Field(default=None, min_length=1, max_length=50000)
    model_preference: ValidModel | None = None
    tools: list[ValidTool] | None = None
    max_steps: int | None = Field(default=None, ge=1, le=50)
    max_budget: float | None = Field(default=None, ge=0.01, le=10.0)
    is_public: bool | None = None


class AgentOut(BaseModel):
    id: str
    name: str
    description: str | None
    system_prompt: str
    model_preference: str
    tools: list[str]
    max_steps: int
    max_budget: float
    is_public: bool
    clone_count: int
    version: int
    total_runs: int
    success_rate: float
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MarketplaceAgentOut(BaseModel):
    id: str
    name: str
    description: str | None
    system_prompt: str
    model_preference: str
    tools: list[str]
    max_steps: int
    max_budget: float
    total_runs: int
    success_rate: float
    clone_count: int
    creator_name: str
    creator_id: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
