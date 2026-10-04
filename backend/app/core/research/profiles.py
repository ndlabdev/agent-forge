"""Research depth profiles: how much each depth searches, reads and writes,
what it costs, and which plans may use it."""

from __future__ import annotations

from dataclasses import dataclass

from app.config import get_settings


@dataclass(frozen=True)
class DepthProfile:
    name: str
    max_subquestions: int
    queries_per_subquestion: int
    pages_per_subquestion: int
    reflection_rounds: int
    report_words: str  # guidance for the writer, e.g. "800-1200"
    credit_multiplier: int  # × the model's per-run credit cost


PROFILES: dict[str, DepthProfile] = {
    "quick": DepthProfile("quick", 3, 2, 3, 0, "800-1200", 5),
    "standard": DepthProfile("standard", 5, 3, 4, 1, "1500-2500", 12),
    "deep": DepthProfile("deep", 7, 3, 6, 2, "3000-5000", 25),
}
DEPTHS = tuple(PROFILES)
DEFAULT_DEPTH = "quick"


def profile(depth: str | None) -> DepthProfile:
    return PROFILES.get(depth or DEFAULT_DEPTH, PROFILES[DEFAULT_DEPTH])


def allowed_depths(tier: str) -> list[str]:
    s = get_settings()
    raw = {
        "free": s.RESEARCH_DEPTHS_FREE,
        "pro": s.RESEARCH_DEPTHS_PRO,
        "business": s.RESEARCH_DEPTHS_BUSINESS,
    }.get(tier, s.RESEARCH_DEPTHS_FREE)
    return [d.strip() for d in raw.split(",") if d.strip() in PROFILES]


def credit_cost(model_credit_cost: int, depth: str | None) -> int:
    """Credits reserved for a research run on a model costing
    *model_credit_cost* per normal run."""
    return max(1, model_credit_cost) * profile(depth).credit_multiplier
