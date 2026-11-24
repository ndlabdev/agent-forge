"""select_model with providers out of quota (core/provider_health,
docs/CORE_CAPABILITIES_ANALYSIS.md C3)."""

from app.core.llm_router import _ModelInfo, select_model


def _m(model_id: str, provider: str, cost: int, free: bool = False) -> _ModelInfo:
    return _ModelInfo(model_id=model_id, provider=provider, credit_cost=cost, input_price=1, output_price=1,
                      is_free_tier=free, max_output_tokens=4096)


MODELS = {m.model_id: m for m in [
    _m("gemini-lite", "google", 1, free=True), _m("gpt-nano", "openai", 1, free=True),
    _m("claude-sonnet", "anthropic", 3), _m("gpt-mid", "openai", 3), _m("claude-opus", "anthropic", 5),
]}
COMPLEX = "analyze " + "x" * 600


def test_auto_routes_around_a_provider_out_of_quota():
    assert select_model("pro", "auto", "hi", MODELS) == "gemini-lite"
    assert select_model("pro", "auto", "hi", MODELS, unavailable=frozenset({"google"})) == "gpt-nano"
    assert select_model("pro", "auto", COMPLEX, MODELS) == "claude-sonnet"
    assert select_model("pro", "auto", COMPLEX, MODELS, unavailable=frozenset({"anthropic"})) == "gpt-mid"
    assert select_model("business", "auto", COMPLEX, MODELS, unavailable=frozenset({"anthropic"})) == "gpt-mid"
    assert select_model("free", "auto", "hi", MODELS, unavailable=frozenset({"google"})) == "gpt-nano"


def test_a_pinned_model_is_kept():
    assert select_model("pro", "claude-sonnet", "hi", MODELS, unavailable=frozenset({"anthropic"})) == "claude-sonnet"


def test_with_every_provider_out_routing_is_as_usual():
    everyone = frozenset({"google", "openai", "anthropic"})
    assert select_model("pro", "auto", "hi", MODELS, unavailable=everyone) == "gemini-lite"


def test_auto_routes_around_a_model_out_of_quota():
    assert select_model("pro", "auto", "hi", MODELS, unavailable_models=frozenset({"gemini-lite"})) == "gpt-nano"
    assert select_model("pro", "auto", COMPLEX, MODELS, unavailable_models=frozenset({"claude-sonnet"})) == "gpt-mid"
    # pinned: kept, as for a provider
    assert select_model("pro", "claude-sonnet", "hi", MODELS, unavailable_models=frozenset({"claude-sonnet"})) == "claude-sonnet"


def test_which_model_a_quota_error_names():
    from app.core.providers.errors import quota_exhausted, quota_model
    carbon = RuntimeError(
        "429 RESOURCE_EXHAUSTED. You exceeded your current quota.\n* Quota exceeded for metric: "
        "generativelanguage.googleapis.com/generate_content_free_tier_input_token_count, limit: 0, model: gemini-4-carbon, "
        "description: per day.\n* Quota exceeded for metric: generativelanguage.googleapis.com/"
        "generate_content_free_tier_requests, limit: 0, model: gemini-4-carbon, description: per minute.\n"
        "Please retry in 50m26.18s.")
    assert quota_exhausted(carbon) and quota_model(carbon) == "gemini-4-carbon"
    assert quota_model(RuntimeError("Error code: 400 - Your credit balance is too low")) is None
    two = RuntimeError("Quota exceeded for metric: a, limit: 0, model: m-1, x\nQuota exceeded for metric: b, limit: 0, model: m-2, y")
    assert quota_model(two) is None  # not one model: the provider's
