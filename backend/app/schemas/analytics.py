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
