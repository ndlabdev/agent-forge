from typing import Literal

from pydantic import BaseModel


class StatusCounts(BaseModel):
    success: int
    error: int
    timeout: int
    pending: int
    running: int


class ModelUsageItem(BaseModel):
    model: str
    run_count: int


class DailyRunItem(BaseModel):
    date: str
    run_count: int


class TopAgentItem(BaseModel):
    agent_id: str
    agent_name: str
    run_count: int
    success_rate: float


class PreviousPeriodComparison(BaseModel):
    total_runs: int
    total_tokens: int
    total_cost: float
    total_credits_used: int
    success_count: int


class AnalyticsOverview(BaseModel):
    period_days: int
    total_runs: int
    status_counts: StatusCounts
    total_tokens: int
    total_cost: float
    total_credits_used: int
    avg_duration_ms: float | None
    model_usage: list[ModelUsageItem]
    daily_runs: list[DailyRunItem]
    top_agents: list[TopAgentItem]
    previous: PreviousPeriodComparison | None = None


# ── Error Trends ──────────────────────────────────────────────


class DailyErrorItem(BaseModel):
    date: str
    error_count: int
    total_count: int
    error_rate: float


class ErrorCategoryItem(BaseModel):
    category: str
    count: int


class ErrorTrendData(BaseModel):
    period_days: int
    daily: list[DailyErrorItem]
    categories: list[ErrorCategoryItem]


# ── Cost Trends ───────────────────────────────────────────────


class DailyCostItem(BaseModel):
    date: str
    total_cost: float
    total_tokens: int
    run_count: int


class CostTrendData(BaseModel):
    period_days: int
    daily: list[DailyCostItem]
    total_cost: float
    total_tokens: int
    avg_cost_per_run: float


# ── Model Comparison ─────────────────────────────────────────


class ModelComparisonItem(BaseModel):
    model: str
    run_count: int
    success_rate: float
    avg_duration_ms: float | None
    avg_tokens: float
    avg_cost: float
    total_cost: float


class ModelComparisonData(BaseModel):
    period_days: int
    models: list[ModelComparisonItem]


# ── Agent Analytics ──────────────────────────────────────────


class DailyMetricItem(BaseModel):
    date: str
    value: float


class DailySuccessItem(BaseModel):
    date: str
    # None on a day with no finished run — not 0%.
    value: float | None


class DailyOutcomeItem(BaseModel):
    date: str
    succeeded: int
    failed: int    # errors and time-outs
    other: int     # cancelled, or not finished yet
    cost: float


class RecentErrorItem(BaseModel):
    run_id: str
    error_message: str
    error_category: str
    created_at: str


class AgentAnalyticsData(BaseModel):
    """An agent's own runs — not eval runs, not runs as a step of another
    agent (counted apart) — the same runs as its Overview."""
    period_days: int
    # "everyone": its managers see every run; "yours": others, their own.
    scope: Literal["everyone", "yours"]
    total_runs: int
    succeeded: int
    failed: int
    # Of the finished runs (succeeded + failed); None when none finished.
    success_rate: float | None
    avg_duration_ms: float | None
    median_duration_ms: float | None
    p95_duration_ms: float | None
    total_cost: float
    eval_runs: int
    step_runs: int
    daily: list[DailyOutcomeItem]
    daily_runs: list[DailyRunItem]
    daily_success_rate: list[DailySuccessItem]
    daily_cost: list[DailyMetricItem]
    recent_errors: list[RecentErrorItem]
    model_usage: list[ModelUsageItem]


# ── Scheduled vs Manual ─────────────────────────────────────


class TriggerTypeStats(BaseModel):
    run_count: int
    success_rate: float
    avg_duration_ms: float | None
    total_cost: float


class ScheduledVsManualData(BaseModel):
    period_days: int
    scheduled: TriggerTypeStats
    manual: TriggerTypeStats
