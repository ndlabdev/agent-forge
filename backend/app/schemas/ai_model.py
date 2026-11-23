from datetime import datetime

from pydantic import BaseModel, Field


class AIModelOut(BaseModel):
    """Public model info for agent creation UI and frontend."""

    model_id: str
    display_name: str
    provider: str
    description: str | None = None
    input_price: float
    output_price: float
    credit_cost: int
    is_free_tier: bool
    # The least plan that may pick it (None: Free if is_free_tier, else Pro).
    min_tier: str | None = None
    context_window: int
    max_output_tokens: int
    supports_tools: bool
    supports_vision: bool
    supports_streaming: bool
    icon: str
    color: str
    needs_pricing: bool = False

    model_config = {"from_attributes": True}


class AIModelAdminOut(AIModelOut):
    """Admin view with extra fields."""

    id: str
    is_active: bool
    sort_order: int
    created_at: datetime
    updated_at: datetime


class AIModelCreate(BaseModel):
    model_id: str = Field(min_length=1, max_length=100)
    display_name: str = Field(min_length=1, max_length=100)
    provider: str = Field(min_length=1, max_length=30)
    description: str | None = Field(default=None, max_length=500)
    input_price: float = Field(ge=0)
    output_price: float = Field(ge=0)
    credit_cost: int = Field(ge=1, le=100)
    is_free_tier: bool = False
    context_window: int = Field(default=200000, ge=1000)
    max_output_tokens: int = Field(default=4096, ge=256)
    supports_tools: bool = True
    supports_vision: bool = True
    supports_streaming: bool = True
    icon: str = Field(default="i-lucide-brain", max_length=50)
    color: str = Field(default="#60a5fa", max_length=20)
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0)


class AIModelUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    input_price: float | None = Field(default=None, ge=0)
    output_price: float | None = Field(default=None, ge=0)
    credit_cost: int | None = Field(default=None, ge=1, le=100)
    is_free_tier: bool | None = None
    context_window: int | None = Field(default=None, ge=1000)
    max_output_tokens: int | None = Field(default=None, ge=256)
    supports_tools: bool | None = None
    supports_vision: bool | None = None
    supports_streaming: bool | None = None
    icon: str | None = Field(default=None, max_length=50)
    color: str | None = Field(default=None, max_length=20)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0)
