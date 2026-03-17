from datetime import datetime

from pydantic import BaseModel, Field


class UsageAlertUpdate(BaseModel):
    low_credit_enabled: bool = True
    low_credit_threshold: int = Field(default=20, ge=1, le=10000)
    monthly_budget_enabled: bool = False
    monthly_budget_limit: int = Field(default=0, ge=0, le=100000)
    alert_in_app: bool = True
    alert_email: bool = False


class UsageAlertOut(BaseModel):
    id: str
    user_id: str
    low_credit_enabled: bool
    low_credit_threshold: int
    monthly_budget_enabled: bool
    monthly_budget_limit: int
    alert_in_app: bool
    alert_email: bool
    last_low_credit_alert_at: datetime | None
    last_budget_alert_at: datetime | None
    monthly_spending: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
