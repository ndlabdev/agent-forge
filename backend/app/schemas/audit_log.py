from datetime import datetime

from pydantic import BaseModel


class AuditLogOut(BaseModel):
    id: str
    action: str
    ip_address: str | None
    user_agent: str | None
    details: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
