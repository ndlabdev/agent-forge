"""GET /dashboard/summary (docs/DASHBOARD_PLAN.md §7)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class SpaceOut(BaseModel):
    org_id: str | None
    name: str | None
    # An organization's owner or admin sees everyone's runs and credits in it.
    everyone: bool


class AttentionExample(BaseModel):
    id: str | None
    name: str
    count: int | None = None
    detail: str | None = None
    reason: str | None = None
    at: datetime | None = None
    # The organization it belongs to; None: yours.
    space: str | None = None


class AttentionItem(BaseModel):
    kind: Literal["approvals", "failed_runs", "paused_schedules", "kb_documents", "mcp_servers",
                  "alerts_fired", "webhook_callbacks", "low_credits"]
    count: int
    examples: list[AttentionExample]
    agents: int | None = None
    threshold: int | None = None


class DashboardRun(BaseModel):
    id: str
    agent_id: str
    agent_name: str
    task: str
    status: str
    created_at: datetime
    source: str
    duration_ms: int | None = None


class RunningOut(BaseModel):
    working: int
    waiting: int
    runs: list[DashboardRun]


class UpcomingOut(BaseModel):
    id: str
    agent_id: str
    agent_name: str
    task: str
    next_run_at: datetime


class DailyOut(BaseModel):
    date: str
    succeeded: int
    failed: int
    other: int


class PreviousOut(BaseModel):
    runs: int
    failed: int


class NumbersOut(BaseModel):
    runs: int
    succeeded: int
    failed: int
    success_rate: float | None
    daily: list[DailyOut]
    previous: PreviousOut


class CreditsOut(BaseModel):
    balance: int
    tier: str
    monthly: int
    used: int
    previous_used: int
    used_by: Literal["everyone", "you"]
    can_top_up: bool


class GettingStartedOut(BaseModel):
    agent: bool
    run: bool
    knowledge: bool
    automation: bool


class DashboardSummary(BaseModel):
    space: SpaceOut
    period_days: int
    attention: list[AttentionItem]
    running: RunningOut
    upcoming: list[UpcomingOut]
    numbers: NumbersOut
    credits: CreditsOut
    recent_runs: list[DashboardRun]
    getting_started: GettingStartedOut


class DashboardSummaryResponse(BaseModel):
    status: str = "success"
    data: DashboardSummary
