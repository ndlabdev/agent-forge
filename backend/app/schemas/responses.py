"""Generic API response wrappers for OpenAPI documentation."""

from datetime import datetime

from pydantic import BaseModel

from app.schemas.audit_log import AuditLogOut
from app.schemas.agent import AgentExport, AgentOut, MarketplaceAgentOut
from app.schemas.platform_key import (
    PlatformKeyCreated,
    PlatformKeyOut,
    PlatformKeyStatsOut,
    PlatformKeyWebhookCreated,
    PlatformKeyWebhookOut,
)
from app.schemas.review import ReviewOut, ReviewSummary
from app.schemas.org import OrgOut, OrgMemberOut, OrgInvitationOut, OrgWithRoleOut
from app.schemas.agent_version import AgentVersionDiff, AgentVersionOut, AgentVersionSummary
from app.schemas.agent_template import AgentTemplateOut
from app.schemas.analytics import (
    AgentAnalyticsData,
    AnalyticsOverview,
    CostTrendData,
    ErrorTrendData,
    ModelComparisonData,
    ScheduledVsManualData,
)
from app.schemas.api_key import ApiKeyOut
from app.schemas.secret import SecretOut
from app.schemas.prompt_template import (
    MarketplacePromptOut,
    PromptRenderOut,
    PromptTemplateDetail,
    PromptTemplateOut,
    PromptVersionOut,
    PromptVersionSummary,
)
from app.schemas.widget import WidgetOut, WidgetPublicConfig
from app.schemas.approval import ApprovalDetailOut, ApprovalRequestOut
from app.schemas.batch_run import BatchRunOut, BatchRunDetailOut, BatchRunEstimate
from app.schemas.auth import TokenData, TwoFactorChallengeData, TwoFactorSetupData, TwoFactorBackupCodesData
from app.schemas.notification import NotificationOut
from app.schemas.notification_setting import NotificationSettingOut
from app.schemas.run import RunListOut, RunOut, SandboxRunOut
from app.schemas.schedule import ScheduleOut
from app.schemas.user import UserOut
from app.schemas.webhook import WebhookOut
from app.schemas.workflow import WorkflowOut, WorkflowRunOut


# ── Base wrappers ──────────────────────────────────────────────


class SuccessResponse(BaseModel):
    status: str = "success"


class MessageResponse(SuccessResponse):
    message: str


# ── Auth ───────────────────────────────────────────────────────


class TokenResponse(SuccessResponse):
    data: TokenData


class TwoFactorChallengeResponse(SuccessResponse):
    data: TwoFactorChallengeData


class TwoFactorSetupResponse(SuccessResponse):
    data: TwoFactorSetupData


class TwoFactorBackupCodesResponse(SuccessResponse):
    data: TwoFactorBackupCodesData


# ── User ───────────────────────────────────────────────────────


class UserResponse(SuccessResponse):
    data: UserOut


class CreditsQuota(BaseModel):
    current: int
    monthly_allowance: int


class ConcurrentRunsQuota(BaseModel):
    current: int
    limit: int


class AgentsQuota(BaseModel):
    current: int


class SchedulesQuota(BaseModel):
    current: int
    limit_per_agent: int


class QuotasOut(BaseModel):
    tier: str
    credits: CreditsQuota
    concurrent_runs: ConcurrentRunsQuota
    agents: AgentsQuota
    schedules: SchedulesQuota


class QuotasResponse(SuccessResponse):
    data: QuotasOut


# ── Agent ──────────────────────────────────────────────────────


class AgentResponse(SuccessResponse):
    data: AgentOut


class AgentExportResponse(SuccessResponse):
    data: AgentExport


class AgentListMeta(BaseModel):
    next_cursor: str | None
    total: int | None = None


class AgentListResponse(SuccessResponse):
    data: list[AgentOut]
    meta: AgentListMeta


# ── Marketplace ───────────────────────────────────────────────


class MarketplaceAgentResponse(SuccessResponse):
    data: MarketplaceAgentOut


class MarketplaceListMeta(BaseModel):
    next_cursor: str | None
    total: int | None = None


class MarketplaceListResponse(SuccessResponse):
    data: list[MarketplaceAgentOut]
    meta: MarketplaceListMeta


# ── Reviews ──────────────────────────────────────────────────


class ReviewResponse(SuccessResponse):
    data: ReviewOut


class ReviewListMeta(BaseModel):
    next_cursor: str | None


class ReviewListResponse(SuccessResponse):
    data: list[ReviewOut]
    meta: ReviewListMeta


class ReviewSummaryResponse(SuccessResponse):
    data: ReviewSummary


# ── Agent Versions ────────────────────────────────────────────


class AgentVersionResponse(SuccessResponse):
    data: AgentVersionOut


class AgentVersionListMeta(BaseModel):
    next_cursor: str | None
    total: int


class AgentVersionListResponse(SuccessResponse):
    data: list[AgentVersionSummary]
    meta: AgentVersionListMeta


class AgentVersionDiffResponse(SuccessResponse):
    data: list[AgentVersionDiff]


# ── Run ────────────────────────────────────────────────────────


class RunResponse(SuccessResponse):
    data: RunOut


class SandboxRunResponse(SuccessResponse):
    data: SandboxRunOut


class RunListMeta(BaseModel):
    next_cursor: str | None
    total: int
    counts: dict[str, int]


class RunListResponse(SuccessResponse):
    data: list[RunListOut]
    meta: RunListMeta


# ── API Key ────────────────────────────────────────────────────


class ApiKeyResponse(SuccessResponse):
    data: ApiKeyOut


class ApiKeyListResponse(SuccessResponse):
    data: list[ApiKeyOut]


# ── Secrets ───────────────────────────────────────────────────


class SecretResponse(SuccessResponse):
    data: SecretOut


class SecretListResponse(SuccessResponse):
    data: list[SecretOut]


# ── Widgets ───────────────────────────────────────────────────


class WidgetResponse(SuccessResponse):
    data: WidgetOut | None


class WidgetPublicConfigResponse(SuccessResponse):
    data: WidgetPublicConfig


# ── Batch Runs ────────────────────────────────────────────────


class BatchRunResponse(SuccessResponse):
    data: BatchRunOut


class BatchRunDetailResponse(SuccessResponse):
    data: BatchRunDetailOut


class BatchRunListResponse(SuccessResponse):
    data: list[BatchRunOut]


class BatchRunEstimateResponse(SuccessResponse):
    data: BatchRunEstimate


# ── Approvals ─────────────────────────────────────────────────


class ApprovalRequestResponse(SuccessResponse):
    data: ApprovalRequestOut


class ApprovalRequestListResponse(SuccessResponse):
    data: list[ApprovalRequestOut]


class ApprovalDetailResponse(SuccessResponse):
    data: ApprovalDetailOut


# ── Billing ────────────────────────────────────────────────────


class CheckoutUrlData(BaseModel):
    url: str


class CheckoutResponse(SuccessResponse):
    data: CheckoutUrlData


class TransactionItem(BaseModel):
    id: str
    type: str
    amount: int
    balance_after: int
    description: str | None
    created_at: datetime | None


class TransactionListMeta(BaseModel):
    total: int
    page: int
    limit: int


class TransactionListResponse(SuccessResponse):
    data: list[TransactionItem]
    meta: TransactionListMeta


class SubscriptionOut(BaseModel):
    plan: str | None
    status: str | None
    current_period_end: datetime | None
    cancel_at_period_end: bool


class SubscriptionResponse(SuccessResponse):
    data: SubscriptionOut


class PortalUrlData(BaseModel):
    url: str


class PortalResponse(SuccessResponse):
    data: PortalUrlData


# ── Schedule ──────────────────────────────────────────────────


class ScheduleResponse(SuccessResponse):
    data: ScheduleOut


class ScheduleListMeta(BaseModel):
    total: int
    page: int
    limit: int


class ScheduleListResponse(SuccessResponse):
    data: list[ScheduleOut]
    meta: ScheduleListMeta


# ── Notification Settings ────────────────────────────────────


class NotificationSettingResponse(SuccessResponse):
    data: NotificationSettingOut


# ── Notifications ────────────────────────────────────────────


class NotificationListMeta(BaseModel):
    next_cursor: str | None
    total: int
    unread: int


class NotificationListResponse(SuccessResponse):
    data: list[NotificationOut]
    meta: NotificationListMeta


class UnreadCountResponse(SuccessResponse):
    data: dict  # {"count": int}


# ── Agent Templates ──────────────────────────────────────────


class AgentTemplateListResponse(SuccessResponse):
    data: list[AgentTemplateOut]


# ── Prompt Library ───────────────────────────────────────────


class PromptTemplateResponse(SuccessResponse):
    data: PromptTemplateOut


class PromptTemplateDetailResponse(SuccessResponse):
    data: PromptTemplateDetail


class PromptTemplateListResponse(SuccessResponse):
    data: list[PromptTemplateOut]


class PromptVersionResponse(SuccessResponse):
    data: PromptVersionOut


class PromptVersionListResponse(SuccessResponse):
    data: list[PromptVersionSummary]


class PromptRenderResponse(SuccessResponse):
    data: PromptRenderOut


class MarketplacePromptResponse(SuccessResponse):
    data: MarketplacePromptOut


class MarketplacePromptListResponse(SuccessResponse):
    data: list[MarketplacePromptOut]
    meta: dict


# ── Webhooks ────────────────────────────────────────────────────


class WebhookResponse(SuccessResponse):
    data: WebhookOut


# ── Analytics ──────────────────────────────────────────────────


class AnalyticsResponse(SuccessResponse):
    data: AnalyticsOverview


class ErrorTrendResponse(SuccessResponse):
    data: ErrorTrendData


class CostTrendResponse(SuccessResponse):
    data: CostTrendData


class ModelComparisonResponse(SuccessResponse):
    data: ModelComparisonData


class AgentAnalyticsResponse(SuccessResponse):
    data: AgentAnalyticsData


class ScheduledVsManualResponse(SuccessResponse):
    data: ScheduledVsManualData


# ── Workflows ─────────────────────────────────────────────────


class WorkflowResponse(SuccessResponse):
    data: WorkflowOut


class WorkflowListMeta(BaseModel):
    next_cursor: str | None
    total: int


class WorkflowListResponse(SuccessResponse):
    data: list[WorkflowOut]
    meta: WorkflowListMeta


class WorkflowRunResponse(SuccessResponse):
    data: WorkflowRunOut


class WorkflowRunListMeta(BaseModel):
    next_cursor: str | None
    total: int


class WorkflowRunListResponse(SuccessResponse):
    data: list[WorkflowRunOut]
    meta: WorkflowRunListMeta


# ── Organization ──────────────────────────────────────────────


class OrgResponse(SuccessResponse):
    data: OrgOut


class OrgMemberListResponse(SuccessResponse):
    data: list[OrgMemberOut]


class OrgInvitationListResponse(SuccessResponse):
    data: list[OrgInvitationOut]


class OrgWithRoleListResponse(SuccessResponse):
    data: list[OrgWithRoleOut]


# ── Audit Logs ────────────────────────────────────────────────


class AuditLogListMeta(BaseModel):
    next_cursor: str | None
    total: int


class AuditLogListResponse(SuccessResponse):
    data: list[AuditLogOut]
    meta: AuditLogListMeta


# ── Org Activities ─────────────────────────────────────────────


class OrgActivityListMeta(BaseModel):
    next_cursor: str | None
    total: int


class OrgActivityListResponse(SuccessResponse):
    data: list  # OrgActivityOut with actor_name/actor_avatar
    meta: OrgActivityListMeta


# ── Platform API Keys ──────────────────────────────────────────


class PlatformKeyResponse(SuccessResponse):
    data: PlatformKeyOut


class PlatformKeyCreatedResponse(SuccessResponse):
    data: PlatformKeyCreated


class PlatformKeyListResponse(SuccessResponse):
    data: list[PlatformKeyOut]


class PlatformKeyStatsResponse(SuccessResponse):
    data: PlatformKeyStatsOut


class PlatformKeyWebhookListResponse(SuccessResponse):
    data: list[PlatformKeyWebhookOut]


class PlatformKeyWebhookCreatedResponse(SuccessResponse):
    data: PlatformKeyWebhookCreated


# ── Health ─────────────────────────────────────────────────────


class ServiceCheck(BaseModel):
    status: str
    latency_ms: float | None = None
    error: str | None = None


class HealthResponse(BaseModel):
    status: str
    service: str
    timestamp: str
    checks: dict[str, ServiceCheck]
