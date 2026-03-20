from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

MetricType = Literal["error_rate", "consecutive_failures", "cost_per_day", "avg_duration", "run_count"]
OperatorType = Literal["gt", "gte", "lt", "lte"]


class AlertRuleCreate(BaseModel):
    agent_id: str | None = Field(default=None, max_length=36)
    name: str = Field(min_length=2, max_length=200)
    metric: MetricType
    operator: OperatorType
    threshold: float = Field(gt=0)
    window_minutes: int = Field(default=60, ge=5, le=1440)
    cooldown_minutes: int = Field(default=60, ge=5, le=1440)
    channel_in_app: bool = True
    channel_email: bool = False


class AlertRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    metric: MetricType | None = None
    operator: OperatorType | None = None
    threshold: float | None = Field(default=None, gt=0)
    window_minutes: int | None = Field(default=None, ge=5, le=1440)
    cooldown_minutes: int | None = Field(default=None, ge=5, le=1440)
    channel_in_app: bool | None = None
    channel_email: bool | None = None
    is_active: bool | None = None


class AlertRuleOut(BaseModel):
    id: str
    user_id: str
    agent_id: str | None = None
    agent_name: str | None = None
    name: str
    metric: str
    operator: str
    threshold: float
    window_minutes: int
    cooldown_minutes: int
    channel_in_app: bool
    channel_email: bool
    is_active: bool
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
    metric: str
    metric_value: float
    threshold: float
    operator: str
    message: str
    created_at: datetime

    model_config = {"from_attributes": True}
