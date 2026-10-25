"""The pricing pages' numbers (frontend/app/utils/plan-limits.json) match the
backend constants that enforce them — so the landing page, /pricing and the
billing page never promise what the app doesn't do (docs/LANDING_PLAN.md L3)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.api.v1.billing import CREDIT_PACKS, PLAN_CONFIG
from app.config import Settings
from app.core.engine import TIER_IMAGE_LIMITS
from app.core.llm_router import TIER_CONCURRENT_LIMITS
from app.core.rate_limit import RUNS_PER_MINUTE
from app.models.user import User
from app.schemas.knowledge_base import KB_TIER_LIMITS

LIMITS_FILE = Path(__file__).resolve().parents[2] / "frontend" / "app" / "utils" / "plan-limits.json"
TIERS = ("free", "pro", "business")

if not LIMITS_FILE.exists():  # the backend image alone has no frontend
    pytest.skip("frontend/app/utils/plan-limits.json not found", allow_module_level=True)

LIMITS = json.loads(LIMITS_FILE.read_text())


def _default(name: str):
    """A setting's coded default — what the pages describe, whatever the env says."""
    return Settings.model_fields[name].default


def test_credits_match_signup_grant_and_plan_config():
    assert LIMITS["free"]["credits"] == User.__table__.c.credits.default.arg
    for tier in ("pro", "business"):
        assert LIMITS[tier]["credits"] == PLAN_CONFIG[tier]["monthly_credits"]


@pytest.mark.parametrize("tier", TIERS)
def test_run_and_image_limits(tier):
    plan = LIMITS[tier]
    assert plan["concurrentRuns"] == TIER_CONCURRENT_LIMITS[tier]
    assert plan["runsPerMinute"] == RUNS_PER_MINUTE
    assert plan["imagesPerRun"] == TIER_IMAGE_LIMITS[tier]["max_images"]
    assert plan["imageSizeMb"] == TIER_IMAGE_LIMITS[tier]["max_image_size_mb"]
    assert plan["generatedImagesPerDay"] == _default(f"IMAGE_GEN_DAILY_LIMIT_{tier.upper()}")


@pytest.mark.parametrize("tier", TIERS)
def test_knowledge_and_research_limits(tier):
    plan = LIMITS[tier]
    assert plan["knowledgeBases"] == KB_TIER_LIMITS[tier]["max_kbs"]
    assert plan["knowledgeStorageMb"] == KB_TIER_LIMITS[tier]["max_storage_mb"]
    assert plan["knowledgeUploadsPerHour"] == KB_TIER_LIMITS[tier]["uploads_per_hour"]
    assert plan["knowledgeReprocessingPerHour"] == KB_TIER_LIMITS[tier]["reprocessing_per_hour"]
    assert plan["knowledgePassagesPerDay"] == KB_TIER_LIMITS[tier]["passages_per_day"]
    depths = [d.strip() for d in _default(f"RESEARCH_DEPTHS_{tier.upper()}").split(",")]
    assert plan["researchDepths"] == depths


@pytest.mark.parametrize("tier", TIERS)
def test_browser_agent_plans(tier):
    allowed = [t.strip() for t in _default("BROWSER_TIERS").split(",")]
    assert LIMITS[tier]["browserAgent"] == (tier in allowed)


@pytest.mark.parametrize("tier", TIERS)
def test_evals_plans(tier):
    # eval_harness._require_paid refuses Free; the plans that may run evals at once are the rest.
    from app.api.v1.eval_harness import EVALS_AT_ONCE
    assert LIMITS[tier]["evals"] == (tier in EVALS_AT_ONCE)


def test_credit_packs_match_checkout():
    assert [(p["credits"], p["priceCents"]) for p in LIMITS["creditPacks"]] == [
        (credits, cents) for credits, cents, _ in CREDIT_PACKS.values()
    ]


def test_every_paid_plan_has_a_config():
    assert set(PLAN_CONFIG) == {"pro", "business"}
