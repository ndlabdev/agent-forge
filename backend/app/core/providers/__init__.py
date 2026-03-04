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
        else:
            raise ValueError(f"Unknown provider: {provider}")
    return _adapters[provider]


__all__ = ["LLMResponse", "ProviderAdapter", "StreamEvent", "ToolCall", "get_adapter"]
