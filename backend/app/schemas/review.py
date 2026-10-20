from datetime import datetime

from pydantic import BaseModel, Field, field_validator


def _strip_optional_text(v: str | None) -> str | None:
    if v is not None:
        v = v.strip()
        return v if v else None
    return None


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)

    _strip_comment = field_validator("comment", mode="before")(_strip_optional_text)


class ReviewUpdate(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)

    _strip_comment = field_validator("comment", mode="before")(_strip_optional_text)


class ReviewOut(BaseModel):
    """A review as anyone sees it: a public name, never the account id
    (docs/MARKETPLACE_PLAN.md MK0)."""
    id: str
    agent_id: str
    reviewer_name: str = ""
    # The viewer wrote it.
    is_mine: bool = False
    rating: int
    comment: str | None
    is_edited: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ReviewSummary(BaseModel):
    avg_rating: float
    review_count: int
    distribution: dict[str, int]  # {"1": 0, "2": 1, "3": 5, ...}
