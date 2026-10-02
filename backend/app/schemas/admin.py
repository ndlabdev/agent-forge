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
    has_password: bool = True
    oauth_provider: str | None = None
    oauth_providers: list[str] = []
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
    email_report_frequency: str = "off"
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
    description: str | None = Field(None, max_length=1000)
    input_schema: dict[str, Any] | None = None
    category: str | None = Field(None, min_length=1, max_length=50)
    is_active: bool | None = None
    config: dict[str, Any] | None = None
    sort_order: int | None = Field(None, ge=0)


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
    cache_read_price: float | None = None
    cache_write_price: float | None = None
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
    needs_pricing: bool = False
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
    # Prompt-cache prices; omit to derive from input_price (provider default).
    cache_read_price: float | None = Field(default=None, ge=0)
    cache_write_price: float | None = Field(default=None, ge=0)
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
    cache_read_price: float | None = Field(default=None, ge=0)
    cache_write_price: float | None = Field(default=None, ge=0)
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
    needs_pricing: bool | None = None
    sort_order: int | None = Field(default=None, ge=0)


# ── Workflow Management ──────────────────────────────────────


class WorkflowSortField(str, Enum):
    """Sortable fields for admin workflow list."""

    NAME = "name"
    STEP_COUNT = "step_count"
    CREATED_AT = "created_at"


class AdminWorkflowOut(BaseModel):
    """Workflow item in admin workflow list."""

    id: str
    name: str
    description: str | None = None
    is_active: bool
    total_runs: int = 0
    step_count: int = 0
    owner_email: str
    user_id: str
    created_at: datetime


class AdminWorkflowDetail(AdminWorkflowOut):
    """Extended workflow detail for admin view."""

    steps: list[Any] = Field(default_factory=list)
    updated_at: datetime | None = None


class AdminWorkflowUpdate(BaseModel):
    """Fields an admin can modify on a workflow."""

    is_active: bool | None = None


class WorkflowRunSortField(str, Enum):
    """Sortable fields for admin workflow-run list."""

    STATUS = "status"
    TOTAL_COST = "total_cost"
    CREDITS = "total_credits_used"
    DURATION = "duration_ms"
    CREATED_AT = "created_at"


class AdminWorkflowRunOut(BaseModel):
    """Workflow-run item in admin list."""

    id: str
    workflow_id: str
    workflow_name: str | None = None
    status: str
    current_step: int = 0
    total_steps: int = 0
    total_credits_used: int = 0
    total_cost: float = 0
    duration_ms: int | None = None
    owner_email: str | None = None
    created_at: datetime


class AdminWorkflowRunChild(BaseModel):
    """A child run within a workflow-run (one per executed step/branch)."""

    id: str
    agent_id: str
    agent_name: str | None = None
    status: str
    credits_used: int = 0
    total_cost: float = 0


class AdminWorkflowRunDetail(AdminWorkflowRunOut):
    """Extended workflow-run detail for admin view."""

    input: str | None = None
    result: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    child_runs: list[AdminWorkflowRunChild] = Field(default_factory=list)


# ── Knowledge Base Management ────────────────────────────────


class KnowledgeBaseSortField(str, Enum):
    """Sortable fields for admin knowledge base list."""

    NAME = "name"
    DOCUMENT_COUNT = "total_documents"
    CREATED_AT = "created_at"


class AdminKnowledgeBaseOut(BaseModel):
    """Knowledge base item in admin list."""

    id: str
    name: str
    description: str | None = None
    is_active: bool
    status: str = "active"
    total_documents: int = 0
    total_size_bytes: int = 0
    owner_email: str
    user_id: str
    created_at: datetime


class AdminKnowledgeBaseDetail(AdminKnowledgeBaseOut):
    """Extended knowledge base detail for admin view."""

    org_id: str | None = None
    updated_at: datetime | None = None


class AdminKnowledgeBaseUpdate(BaseModel):
    """Fields an admin can modify on a knowledge base."""

    is_active: bool | None = None


# ── Marketplace / Review Management ─────────────────────────


class ReviewSortField(str, Enum):
    """Sortable fields for admin review list."""

    RATING = "rating"
    CREATED_AT = "created_at"


class AdminReviewOut(BaseModel):
    """Review item in admin review list."""

    id: str
    agent_id: str
    agent_name: str
    user_id: str
    user_email: str
    rating: int
    comment: str | None = None
    is_edited: bool = False
    created_at: datetime


class AdminReviewDetail(AdminReviewOut):
    """Extended review detail for admin view."""

    updated_at: datetime | None = None


# ── Custom Tool Management ──────────────────────────────────


class CustomToolSortField(str, Enum):
    """Sortable fields for admin custom tool list."""

    NAME = "name"
    CREATED_AT = "created_at"


class AdminCustomToolOut(BaseModel):
    """Custom tool item in admin list."""

    id: str
    name: str
    display_name: str
    description: str
    http_method: str
    auth_type: str | None = None
    is_active: bool
    owner_email: str
    user_id: str
    created_at: datetime


class AdminCustomToolDetail(AdminCustomToolOut):
    """Extended custom tool detail for admin view."""

    input_schema: dict[str, Any] = Field(default_factory=dict)
    url_template: str
    headers_template: dict[str, Any] = Field(default_factory=dict)
    body_template: dict[str, Any] | None = None
    query_params_template: dict[str, Any] | None = None
    timeout_seconds: int = 15
    updated_at: datetime | None = None


class AdminCustomToolUpdate(BaseModel):
    """Fields an admin can modify on a custom tool."""

    is_active: bool | None = None


# ── MCP Server Management ────────────────────────────────────


class McpServerSortField(str, Enum):
    """Sortable fields for admin MCP server list."""

    NAME = "name"
    TOOL_COUNT = "tool_count"
    CREATED_AT = "created_at"


class AdminMcpServerOut(BaseModel):
    """MCP server item in admin list."""

    id: str
    name: str
    url: str
    transport: str
    is_active: bool
    tool_count: int = 0
    owner_email: str
    user_id: str
    created_at: datetime


class AdminMcpServerDetail(AdminMcpServerOut):
    """Extended MCP server detail for admin view."""

    auth_type: str | None = None
    last_discovered_at: datetime | None = None
    last_error: str | None = None
    updated_at: datetime | None = None


# ── Schedule Management ──────────────────────────────────────


class ScheduleSortField(str, Enum):
    """Sortable fields for admin schedule list."""

    CREATED_AT = "created_at"
    NEXT_RUN_AT = "next_run_at"


class AdminScheduleOut(BaseModel):
    """Schedule item in admin list."""

    id: str
    agent_id: str
    agent_name: str | None = None
    cron_expression: str
    task_description: str
    timezone: str = "UTC"
    is_active: bool
    next_run_at: datetime | None = None
    last_run_at: datetime | None = None
    total_runs: int = 0
    owner_email: str
    user_id: str
    created_at: datetime


class AdminScheduleDetail(AdminScheduleOut):
    """Extended schedule detail for admin view."""

    position: int = 0
    updated_at: datetime | None = None


# ── Webhook Management ───────────────────────────────────────


class WebhookSortField(str, Enum):
    """Sortable fields for admin webhook list."""

    CREATED_AT = "created_at"


class AdminWebhookOut(BaseModel):
    """Webhook item in admin list."""

    id: str
    agent_id: str
    agent_name: str | None = None
    is_active: bool
    total_triggers: int = 0
    last_triggered_at: datetime | None = None
    recent_failures: int = 0
    owner_email: str
    user_id: str
    created_at: datetime


class AdminWebhookDetail(AdminWebhookOut):
    """Extended webhook detail for admin view."""

    callback_url: str | None = None
    callback_secret_hint: str | None = None
    events: list[str] = Field(default_factory=list)
    last_callback_at: datetime | None = None
    updated_at: datetime | None = None


# ── A/B Test Management ──────────────────────────────────────


class ABTestSortField(str, Enum):
    """Sortable fields for admin A/B test list."""

    STATUS = "status"
    CREATED_AT = "created_at"


class AdminABTestOut(BaseModel):
    """A/B test item in admin list."""

    id: str
    agent_id: str
    agent_name: str | None = None
    name: str
    status: str
    variant_count: int = 0
    total_runs: int = 0
    completed_runs: int = 0
    owner_email: str
    user_id: str
    created_at: datetime


class AdminABTestVariantOut(BaseModel):
    """A/B test variant summary."""

    id: str
    name: str
    system_prompt: str | None = None
    model: str | None = None
    avg_cost: float | None = None
    avg_duration_ms: float | None = None
    success_rate: float | None = None
    total_runs: int = 0


class AdminABTestDetail(AdminABTestOut):
    """Extended A/B test detail for admin view."""

    description: str | None = None
    task_count: int = 0
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime | None = None
    variants: list[AdminABTestVariantOut] = Field(default_factory=list)


# ── Fine-Tune Job Management ─────────────────────────────────


class FineTuneJobSortField(str, Enum):
    """Sortable fields for admin fine-tune job list."""

    STATUS = "status"
    CREATED_AT = "created_at"


class AdminFineTuneJobOut(BaseModel):
    """Fine-tune job item in admin list."""

    id: str
    agent_id: str
    agent_name: str | None = None
    base_model: str
    status: str
    trained_tokens: int | None = None
    run_count: int = 0
    error_message: str | None = None
    owner_email: str
    user_id: str
    created_at: datetime


class AdminFineTuneJobDetail(AdminFineTuneJobOut):
    """Extended fine-tune job detail for admin view."""

    dataset_id: str | None = None
    dataset_name: str | None = None
    openai_job_id: str | None = None
    openai_model_id: str | None = None
    epochs: int = 3
    training_file_id: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime | None = None


# ── Alert Rule Management ────────────────────────────────────


class AlertRuleSortField(str, Enum):
    """Sortable fields for admin alert rule list."""

    NAME = "name"
    CREATED_AT = "created_at"


class AdminAlertRuleOut(BaseModel):
    """Alert rule item in admin list."""

    id: str
    name: str
    metric: str
    operator: str
    threshold: float
    window_minutes: int
    is_active: bool
    last_triggered_at: datetime | None = None
    owner_email: str
    user_id: str
    created_at: datetime


class AdminAlertRuleDetail(AdminAlertRuleOut):
    """Extended alert rule detail for admin view."""

    agent_id: str | None = None
    agent_name: str | None = None
    cooldown_minutes: int = 60
    channel_in_app: bool = True
    channel_email: bool = False
    updated_at: datetime | None = None


# ── Platform API Key Management ──────────────────────────────


class PlatformKeySortField(str, Enum):
    """Sortable fields for admin platform API key list."""

    NAME = "name"
    LAST_USED_AT = "last_used_at"
    CREATED_AT = "created_at"


class AdminPlatformKeyOut(BaseModel):
    """Platform API key item in admin list."""

    id: str
    name: str
    key_prefix: str
    is_active: bool
    request_count: int = 0
    error_count: int = 0
    last_used_at: datetime | None = None
    expires_at: datetime | None = None
    owner_email: str
    user_id: str
    created_at: datetime


class AdminPlatformKeyDetail(AdminPlatformKeyOut):
    """Extended platform API key detail for admin view."""

    scopes: list[str] = Field(default_factory=list)
