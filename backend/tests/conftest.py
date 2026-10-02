"""Suite-wide safety nets."""

import pytest


@pytest.fixture(autouse=True)
def _no_real_embedding_calls(monkeypatch):
    """Tests must never reach an embedding provider (a local .env may hold real
    keys). Code under test sees the provider as unavailable — the same path as
    a production outage — unless a test patches `_embed_batch` itself."""
    from app.core import embeddings

    async def _offline(texts):
        raise embeddings.EmbeddingError("embedding provider disabled in tests")

    monkeypatch.setattr(embeddings, "_embed_batch", _offline)
