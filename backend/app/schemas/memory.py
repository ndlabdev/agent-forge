from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.memory import NOTE_CHARS


class MemoryOut(BaseModel):
    id: str
    agent_id: str
    run_id: str | None
    content: str
    kind: str
    pinned: bool
    created_at: datetime
    updated_at: datetime | None = None
    # A saved run from before 2026-10-13 is deleted then.
    expires_at: datetime | None = None

    model_config = {"from_attributes": True}


class MemoryListMeta(BaseModel):
    next_cursor: str | None
    total: int
    # Of the whole agent, whatever the filter: {"note": n, "legacy": m}.
    counts: dict[str, int]


class MemoryListResponse(BaseModel):
    status: Literal["success"] = "success"
    data: list[MemoryOut]
    meta: MemoryListMeta


def _clean(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("A note can't be empty")
    if any(ord(c) < 32 and c not in "\n\t" for c in v):
        raise ValueError("A note can't contain control characters")
    return v


class NoteCreate(BaseModel):
    content: str = Field(min_length=1, max_length=NOTE_CHARS)
    pinned: bool = False

    @field_validator("content")
    @classmethod
    def _content(cls, v: str) -> str:
        return _clean(v)


class NoteUpdate(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=NOTE_CHARS)
    pinned: bool | None = None

    @field_validator("content")
    @classmethod
    def _content(cls, v: str | None) -> str | None:
        return None if v is None else _clean(v)
