from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

MetricType = Literal["error_rate", "consecutive_failures", "credits_per_day", "cost_per_day", "avg_duration", "run_count",
                     "guardrail_flags"]
OperatorType = Literal["gt", "gte", "lt", "lte"]
# While an incident lasts, tell again every hour, 6 hours, day — or never (0).
RemindMinutes = Literal[0, 60, 360, 1440]

_WINDOW = {"ge": 5, "le": 10080}  # 5 minutes to 7 days


def too_few_runs_on_every_agent(metric: str, operator: str, agent_id: str | None) -> bool:
    """"Fewer than N runs" on every agent would hold for each one left idle:
    such a rule ("stops running": fewer than 1 run) watches one agent."""
    return metric == "run_count" and operator in ("lt", "lte") and agent_id is None


class _RuleFields(BaseModel):
    @model_validator(mode="after")
    def _goes_quiet_needs_an_agent(self):
        if too_few_runs_on_every_agent(self.metric, self.operator, self.agent_id):
            raise ValueError("A rule on too few runs watches one agent: choose it")
        return self


class AlertRuleCreate(_RuleFields):
    agent_id: str | None = Field(default=None, max_length=36)
    name: str = Field(min_length=2, max_length=200)
    metric: MetricType
    operator: OperatorType
    threshold: float = Field(gt=0, le=1_000_000_000)
    window_minutes: int = Field(default=60, **_WINDOW)
    min_runs: int = Field(default=5, ge=1, le=1000)
    remind_minutes: RemindMinutes = 1440
    notify_resolved: bool = True
    channel_in_app: bool = True
    channel_email: bool = False


class AlertRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    operator: OperatorType | None = None
    threshold: float | None = Field(default=None, gt=0, le=1_000_000_000)
    window_minutes: int | None = Field(default=None, **_WINDOW)
    min_runs: int | None = Field(default=None, ge=1, le=1000)
    remind_minutes: RemindMinutes | None = None
    notify_resolved: bool | None = None
    channel_in_app: bool | None = None
    channel_email: bool | None = None
    is_active: bool | None = None


class AlertPreviewRequest(_RuleFields):
    agent_id: str | None = Field(default=None, max_length=36)
    metric: MetricType
    operator: OperatorType
    threshold: float = Field(gt=0, le=1_000_000_000)
    window_minutes: int = Field(default=60, **_WINDOW)
    min_runs: int = Field(default=5, ge=1, le=1000)


class AlertSnooze(BaseModel):
    """Snooze for this many minutes (up to a week); 0 wakes it."""
    minutes: int = Field(ge=0, le=10080)


class AlertIncidentMute(BaseModel):
    muted: bool


class AlertRuleOut(BaseModel):
    id: str
    user_id: str
    org_id: str | None = None
    agent_id: str | None = None
    agent_name: str | None = None
    name: str
    metric: str
    operator: str
    threshold: float
    window_minutes: int
    min_runs: int
    remind_minutes: int
    notify_resolved: bool
    channel_in_app: bool
    channel_email: bool
    is_active: bool
    muted_until: datetime | None = None
    state: str
    last_value: float | None = None
    last_checked_at: datetime | None = None
    last_triggered_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AlertEventOut(BaseModel):
    id: str
    rule_id: str
    rule_name: str | None = None
    user_id: str
    agent_id: str | None = None
    agent_name: str | None = None
    incident_id: str | None = None
    kind: str
    metric: str
    metric_value: float
    threshold: float
    operator: str
    message: str
    created_at: datetime

    model_config = {"from_attributes": True}
