from pydantic import BaseModel
from datetime import datetime


class MemoryOut(BaseModel):
    id: str
    agent_id: str
    run_id: str | None
    content: str
    memory_type: str
    created_at: datetime

    model_config = {"from_attributes": True}


class MemoryListMeta(BaseModel):
    next_cursor: str | None
    total: int


class MemoryListResponse(BaseModel):
    data: list[MemoryOut]
    meta: MemoryListMeta
