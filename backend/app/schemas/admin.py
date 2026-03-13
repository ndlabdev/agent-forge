"""Schemas for admin API endpoints."""

from datetime import datetime
from enum import Enum

from typing import Any

from pydantic import BaseModel, Field


# ── User Management ──────────────────────────────────────────


class UserSortField(str, Enum):
    """Sortable fields for admin user list."""

    EMAIL = "email"
    NAME = "name"
    TIER = "tier"
    CREDITS = "credits"
    TOTAL_AGENTS = "total_agents"
    TOTAL_RUNS = "total_runs"
    CREATED_AT = "created_at"
    LAST_LOGIN_AT = "last_login_at"


class SortOrder(str, Enum):
    """Sort direction."""

    ASC = "asc"
    DESC = "desc"


class AdminUserOut(BaseModel):
    """User item in admin user list."""

    id: str
    email: str
    name: str | None
    tier: str
    credits: int
    is_active: bool
    is_admin: bool
    is_verified: bool
    oauth_provider: str | None = None
    total_agents: int = 0
    total_runs: int = 0
    created_at: datetime
    last_login_at: datetime | None = None


class AdminUserUpdate(BaseModel):
    """Fields an admin can modify on a user."""

    tier: str | None = Field(None, pattern=r"^(free|pro|business)$")
    credits: int | None = Field(None, ge=0)
    is_active: bool | None = None
    is_admin: bool | None = None
    is_verified: bool | None = None


class AdminUserDetail(AdminUserOut):
    """Extended user detail for admin view."""

    email_notifications: bool
    email_digest: str
    stripe_customer_id: str | None = None
    subscription_status: str | None = None


class PaginationMeta(BaseModel):
    """Offset-based pagination metadata."""

    page: int
    limit: int
    total: int
    total_pages: int


# ── Agent Management ─────────────────────────────────────────


class AgentSortField(str, Enum):
    """Sortable fields for admin agent list."""

    NAME = "name"
    MODEL = "model_preference"
    TOTAL_RUNS = "total_runs"
    SUCCESS_RATE = "success_rate"
    CLONE_COUNT = "clone_count"
    CREATED_AT = "created_at"


class AdminAgentOut(BaseModel):
    """Agent item in admin agent list."""

    id: str
    name: str
    description: str | None = None
    model_preference: str
    is_active: bool
    is_public: bool
    total_runs: int = 0
    success_rate: float = 0
    clone_count: int = 0
    owner_email: str
    user_id: str
    created_at: datetime


class AdminAgentDetail(AdminAgentOut):
    """Extended agent detail for admin view."""

    system_prompt: str
    tools: list[str] = Field(default_factory=list)
    max_steps: int = 10
    max_budget: float = 0.50
    version: int = 1
    updated_at: datetime | None = None


class AdminAgentUpdate(BaseModel):
    """Fields an admin can modify on an agent."""

    is_active: bool | None = None
    is_public: bool | None = None


# ── Run Management ───────────────────────────────────────────


class RunSortField(str, Enum):
    """Sortable fields for admin run list."""

    STATUS = "status"
    MODEL = "model_used"
    TOTAL_TOKENS = "total_tokens"
    TOTAL_COST = "total_cost"
    CREDITS_USED = "credits_used"
    DURATION_MS = "duration_ms"
    CREATED_AT = "created_at"


class AdminRunOut(BaseModel):
    """Run item in admin run list."""

    id: str
    agent_id: str
    agent_name: str | None = None
    status: str
    task: str | None = None
    model_used: str | None = None
    total_tokens: int = 0
    total_cost: float = 0
    credits_used: int = 0
    duration_ms: int | None = None
    owner_email: str
    created_at: datetime


# ── Organization Management ──────────────────────────────────


class OrgSortField(str, Enum):
    """Sortable fields for admin org list."""

    NAME = "name"
    TIER = "tier"
    CREDITS = "credits"
    MEMBER_COUNT = "member_count"
    CREATED_AT = "created_at"


class AdminOrgOut(BaseModel):
    """Organization item in admin list."""

    id: str
    name: str
    slug: str
    tier: str
    credits: int
    is_active: bool
    owner_email: str | None = None
    member_count: int = 0
    created_at: datetime


class AdminOrgDetail(AdminOrgOut):
    """Extended org detail for admin view."""

    owner_id: str
    stripe_customer_id: str | None = None
    subscription_status: str | None = None
    updated_at: datetime | None = None


class AdminOrgUpdate(BaseModel):
    """Fields an admin can modify on an organization."""

    tier: str | None = Field(None, pattern=r"^(free|pro|business)$")
    credits: int | None = Field(None, ge=0)
    is_active: bool | None = None


# ── Credit Adjustment ────────────────────────────────────────


class CreditAdjustment(BaseModel):
    """Manual credit adjustment by admin."""

    user_id: str | None = None
    org_id: str | None = None
    amount: int = Field(..., description="Positive to add, negative to deduct")
    reason: str = Field(..., min_length=3, max_length=500)


# ── Analytics ────────────────────────────────────────────────


class AdminOverview(BaseModel):
    """Platform-wide overview statistics with comparison data."""

    total_users: int
    active_users_24h: int
    active_users_24h_change: float | None = None
    new_users_7d: int
    new_users_7d_change: float | None = None
    total_agents: int
    total_orgs: int = 0
    total_runs_today: int
    total_runs_today_change: float | None = None
    credits_consumed_today: int
    credits_consumed_today_change: float | None = None
    revenue_today: float = 0.0
    revenue_today_change: float | None = None
    error_rate_today: float


class GrowthPoint(BaseModel):
    """Single data point for growth charts."""

    date: str
    count: int


class AdminGrowthData(BaseModel):
    """Growth trends for admin dashboard."""

    users: list[GrowthPoint]
    runs: list[GrowthPoint]
    agents: list[GrowthPoint]


# ── Admin Audit Log ──────────────────────────────────────────


class AdminAuditLogOut(BaseModel):
    """Admin audit log entry."""

    id: str
    admin_id: str
    admin_email: str | None = None
    action: str
    target_type: str
    target_id: str
    changes: str | None = None
    ip_address: str | None = None
    created_at: datetime


# ── Tool Management ─────────────────────────────────────────


class ToolSortField(str, Enum):
    """Sortable fields for admin tool list."""

    NAME = "name"
    CATEGORY = "category"
    IS_ACTIVE = "is_active"
    SORT_ORDER = "sort_order"
    CREATED_AT = "created_at"


class AdminToolOut(BaseModel):
    """Tool item in admin tool list."""

    id: str
    name: str
    display_name: str
    description: str
    input_schema: dict[str, Any]
    category: str
    is_active: bool
    config: dict[str, Any] = Field(default_factory=dict)
    sort_order: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AdminToolUpdate(BaseModel):
    """Fields an admin can modify on a tool."""

    display_name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = None
    input_schema: dict[str, Any] | None = None
    category: str | None = Field(None, min_length=1, max_length=50)
    is_active: bool | None = None
    config: dict[str, Any] | None = None
    sort_order: int | None = None


# ── AI Models ────────────────────────────────────────────────


class AIModelSortField(str, Enum):
    """Sortable fields for admin AI model list."""

    MODEL_ID = "model_id"
    PROVIDER = "provider"
    CREDIT_COST = "credit_cost"
    IS_ACTIVE = "is_active"
    SORT_ORDER = "sort_order"
    CREATED_AT = "created_at"


class AdminAIModelOut(BaseModel):
    """AI model item in admin list."""

    id: str
    model_id: str
    display_name: str
    provider: str
    description: str | None
    input_price: float
    output_price: float
    credit_cost: int
    is_free_tier: bool
    context_window: int
    max_output_tokens: int
    supports_tools: bool
    supports_vision: bool
    supports_streaming: bool
    icon: str
    color: str
    is_active: bool
    sort_order: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AdminAIModelCreate(BaseModel):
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


class AdminAIModelUpdate(BaseModel):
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
