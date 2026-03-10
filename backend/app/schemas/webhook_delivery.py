from datetime import datetime

from pydantic import BaseModel


class WebhookDeliveryOut(BaseModel):
    id: str
    webhook_id: str
    run_id: str | None
    event: str
    url: str
    status_code: int | None
    success: bool
    error_message: str | None
    duration_ms: int | None
    created_at: datetime

    model_config = {"from_attributes": True}
