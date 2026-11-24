"""The November 2026 model lineup: who may run what, what auto picks, long
prompts priced at their long price, and the OpenAI request for GPT-6."""

from types import SimpleNamespace

import pytest

from app.core import llm_router
from app.core.llm_router import _ModelInfo, allowed_on, estimate_cost, select_model


def _m(mid: str, provider: str, credits: int, free: bool = False, **kw) -> _ModelInfo:
    return _ModelInfo(model_id=mid, provider=provider, credit_cost=credits, input_price=kw.pop("inp", 1.0),
                      output_price=kw.pop("out", 5.0), is_free_tier=free, max_output_tokens=8000, **kw)


CATALOG = {m.model_id: m for m in [
    _m("gemini-3.5-flash-lite", "google", 1, free=True),
    _m("claude-haiku-5-5", "anthropic", 1, free=True),
    _m("claude-sonnet-5-5", "anthropic", 3),
    _m("gpt-6.1-terra", "openai", 3),
    _m("claude-opus-5-5", "anthropic", 5),
    _m("gemini-4-carbon", "google", 5),
    _m("claude-fable-5-2", "anthropic", 12, min_tier="business"),
]}
COMPLEX = "Analyze and compare these three vendors " + "x" * 600


def test_who_may_run_what():
    fable, sonnet, haiku = CATALOG["claude-fable-5-2"], CATALOG["claude-sonnet-5-5"], CATALOG["claude-haiku-5-5"]
    assert [allowed_on(haiku, t) for t in ("free", "pro", "business")] == [True, True, True]
    assert [allowed_on(sonnet, t) for t in ("free", "pro", "business")] == [False, True, True]
    assert [allowed_on(fable, t) for t in ("free", "pro", "business")] == [False, False, True]


def test_auto_never_picks_a_premium_model():
    assert CATALOG[select_model("business", "auto", COMPLEX, db_models=CATALOG)].credit_cost == 5
    assert CATALOG[select_model("pro", "auto", COMPLEX, db_models=CATALOG)].credit_cost == 3


def test_an_agent_set_to_a_premium_model_runs_it_on_business_only():
    assert select_model("business", "claude-fable-5-2", "hi", db_models=CATALOG) == "claude-fable-5-2"
    assert CATALOG[select_model("pro", "claude-fable-5-2", "hi", db_models=CATALOG)].credit_cost == 1
    assert CATALOG[select_model("free", "gpt-6.1-terra", "hi", db_models=CATALOG)].credit_cost == 1


def test_a_long_prompt_is_priced_at_the_long_price():
    haiku = _m("claude-haiku-5-5", "anthropic", 1, free=True, inp=0.10, out=0.50, cache_read_price=0.01,
               long_context_threshold=100_000, long_input_price=0.50, long_output_price=2.50)
    models = {"claude-haiku-5-5": haiku}
    short = estimate_cost("claude-haiku-5-5", 100_000, 1000, db_models=models)
    assert short == pytest.approx((100_000 * 0.10 + 1000 * 0.50) / 1e6)
    long = estimate_cost("claude-haiku-5-5", 120_000, 1000, db_models=models, cache_read_tokens=20_000)
    # All of the call at the long prices; cache reads scale with input (0.01 × 5).
    assert long == pytest.approx((100_000 * 0.50 + 20_000 * 0.05 + 1000 * 2.50) / 1e6)


def test_one_price_when_the_model_has_no_long_price():
    sonnet = _m("claude-sonnet-5-5", "anthropic", 3, inp=2.0, out=10.0)
    assert estimate_cost("claude-sonnet-5-5", 500_000, 0, db_models={"claude-sonnet-5-5": sonnet}) == pytest.approx(1.0)


def test_the_fallback_map_knows_the_lineup():
    for mid in ("claude-haiku-5-5", "claude-fable-5-2", "gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol",
                "gpt-6.2-astra", "gemini-4-hydrogen", "gemini-4-carbon"):
        assert mid in llm_router._FALLBACK_PROVIDER
