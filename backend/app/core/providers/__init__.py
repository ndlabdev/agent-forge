from app.core.providers.base import LLMResponse, ProviderAdapter, StreamEvent, ToolCall

_adapters: dict[str, ProviderAdapter] = {}


def get_adapter(provider: str) -> ProviderAdapter:
    """Return cached adapter instance for a provider."""
    if provider not in _adapters:
        if provider == "anthropic":
            from app.core.providers.anthropic_adapter import AnthropicAdapter
            _adapters[provider] = AnthropicAdapter()
        elif provider == "openai":
            from app.core.providers.openai_adapter import OpenAIAdapter
            _adapters[provider] = OpenAIAdapter()
        elif provider == "google":
            from app.core.providers.google_adapter import GoogleAdapter
            _adapters[provider] = GoogleAdapter()
        elif provider == "fake":
            from app.config import get_settings
            if not get_settings().FAKE_LLM_ENABLED:
                raise ValueError("Unknown provider: fake")
            from app.core.providers.fake_adapter import FakeAdapter
            _adapters[provider] = FakeAdapter()
        else:
            raise ValueError(f"Unknown provider: {provider}")
    return _adapters[provider]


__all__ = ["LLMResponse", "ProviderAdapter", "StreamEvent", "ToolCall", "get_adapter"]
