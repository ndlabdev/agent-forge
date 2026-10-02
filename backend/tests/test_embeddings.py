"""Embedding provider layer: task formatting, batching, retries, shape checks.
The provider call (`_embed_batch`) is faked — no network."""

from __future__ import annotations

import pytest

from app.core import embeddings
from app.core.embeddings import EmbeddingError

# The real provider call, captured at import — before conftest's autouse
# fixture swaps it for an offline stub.
_REAL_EMBED_BATCH = embeddings._embed_batch


@pytest.fixture
def google(monkeypatch):
    monkeypatch.setattr(embeddings.settings, "EMBEDDING_PROVIDER", "google")
    monkeypatch.setattr(embeddings.settings, "EMBEDDING_MODEL", "gemini-embedding-2")
    monkeypatch.setattr(embeddings.settings, "EMBEDDING_DIMENSIONS", 4)


class TestFormat:
    def test_gemini_2_task_prefixes(self, google):
        assert embeddings._format("refund policy", "query", None) == "task: search result | query: refund policy"
        assert embeddings._format("30 days", "document", "Policy.pdf") == "title: Policy.pdf | text: 30 days"
        assert embeddings._format("x", "document", None) == "title: none | text: x"

    def test_openai_uses_raw_text(self, monkeypatch):
        monkeypatch.setattr(embeddings.settings, "EMBEDDING_PROVIDER", "openai")
        monkeypatch.setattr(embeddings.settings, "EMBEDDING_MODEL", "text-embedding-3-large")
        assert embeddings._format("hello", "query", None) == "hello"

    def test_empty_and_oversized_text(self, google):
        # Empty input is replaced by a space: providers reject empty text.
        assert embeddings._format("", "document", None) == "title: none | text:  "
        assert embeddings._format("   ", "query", None).endswith("query:  ")
        long = embeddings._format("a" * 100_000, "query", None)
        assert len(long) < 100_000

    def test_model_id_records_provider_model_dims(self, google):
        assert embeddings.model_id() == "google/gemini-embedding-2@4"


@pytest.mark.asyncio
class TestEmbed:
    async def test_batches_and_preserves_order(self, google, monkeypatch):
        calls = []

        async def fake(batch):
            calls.append(len(batch))
            return [[float(len(t)), 0, 0, 0] for t in batch]

        monkeypatch.setattr(embeddings, "_embed_batch", fake)
        monkeypatch.setattr(embeddings, "_BATCH_SIZE", 3)
        texts = [f"t{i}" * (i + 1) for i in range(7)]
        out = await embeddings.embed(texts, "document")
        assert calls == [3, 3, 1]
        expected = [float(len(embeddings._format(t, "document", None))) for t in texts]
        assert [v[0] for v in out] == expected

    async def test_retries_rate_limit_then_succeeds(self, google, monkeypatch):
        attempts = {"n": 0}

        class RateLimited(Exception):
            code = 429

        async def flaky(batch):
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise RateLimited("quota")
            return [[0.0] * 4 for _ in batch]

        async def no_sleep(_s):
            return None

        monkeypatch.setattr(embeddings, "_embed_batch", flaky)
        monkeypatch.setattr(embeddings.asyncio, "sleep", no_sleep)
        out = await embeddings.embed(["a"], "query")
        assert attempts["n"] == 3 and len(out) == 1

    async def test_non_retryable_error_fails_fast(self, google, monkeypatch):
        attempts = {"n": 0}

        class BadRequest(Exception):
            code = 400

        async def bad(batch):
            attempts["n"] += 1
            raise BadRequest("invalid")

        monkeypatch.setattr(embeddings, "_embed_batch", bad)
        with pytest.raises(EmbeddingError):
            await embeddings.embed(["a"], "query")
        assert attempts["n"] == 1

    async def test_gives_up_after_max_attempts(self, google, monkeypatch):
        class Unavailable(Exception):
            code = 503

        async def down(batch):
            raise Unavailable("down")

        async def no_sleep(_s):
            return None

        monkeypatch.setattr(embeddings, "_embed_batch", down)
        monkeypatch.setattr(embeddings.asyncio, "sleep", no_sleep)
        with pytest.raises(EmbeddingError):
            await embeddings.embed(["a"], "query")

    async def test_empty_input(self, google):
        assert await embeddings.embed([], "document") == []

    async def test_shape_mismatch_detected(self, google, monkeypatch):
        """A provider returning one vector for several texts (what a plain
        string list does on gemini-embedding-2) must fail loudly."""

        class FakeResult:
            embeddings = [type("E", (), {"values": [0.0] * 4})()]

        class FakeModels:
            async def embed_content(self, **_kw):
                return FakeResult()

        fake_client = type("C", (), {"aio": type("A", (), {"models": FakeModels()})()})()
        monkeypatch.setattr(embeddings, "_google", lambda: fake_client)
        with pytest.raises(EmbeddingError, match="shape mismatch"):
            await _REAL_EMBED_BATCH(["a", "b", "c"])

    async def test_conftest_blocks_real_calls_by_default(self, google):
        with pytest.raises(EmbeddingError, match="disabled in tests"):
            await embeddings.embed(["a"], "query")

    async def test_usage_recorded_on_current_run(self, google, monkeypatch):
        """Gemini reports no embedding usage: tokens are estimated (~4 chars/token)
        and priced with EMBEDDING_PRICE_PER_MTOK on the run's RagUsage."""
        from app.core import rag_usage

        class FakeResult:
            embeddings = [type("E", (), {"values": [0.0] * 4})() for _ in range(2)]

        class FakeModels:
            async def embed_content(self, **_kw):
                return FakeResult()

        fake_client = type("C", (), {"aio": type("A", (), {"models": FakeModels()})()})()
        monkeypatch.setattr(embeddings, "_google", lambda: fake_client)
        monkeypatch.setattr(embeddings.settings, "EMBEDDING_PRICE_PER_MTOK", 1.0)
        usage = rag_usage.start()
        await _REAL_EMBED_BATCH(["x" * 400, "y" * 40])
        assert usage.embedding_calls == 1
        assert usage.embedding_tokens == 110 + 2  # 440 chars / 4 + one per text
        assert usage.cost == pytest.approx(112 / 1_000_000)
