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
    # A fact about a person: who (an opaque key, and the name they had then).
    subject_key: str | None = None
    subject_label: str | None = None
    created_at: datetime
    updated_at: datetime | None = None
    # A saved run from before 2026-10-13 is deleted then.
    expires_at: datetime | None = None

    model_config = {"from_attributes": True}


class MemoryListMeta(BaseModel):
    next_cursor: str | None
    total: int
    # Of the whole agent, whatever the filter: {"note": n, "legacy": m, "person": k}.
    counts: dict[str, int]


class PersonOut(BaseModel):
    subject_key: str
    subject_label: str | None
    facts: int
    last_used_at: datetime | None
    updated_at: datetime
    # The person looking is this one.
    is_you: bool = False
    # Whether the one looking may read the facts: only about themselves. (The
    # owner of the agent's organization sees who and how many, to forget on request.)
    can_read: bool = False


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
