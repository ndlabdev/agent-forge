"""Text embeddings for RAG — provider-neutral, async, batched, retried.

Every vector stored in Postgres records the model that produced it
(`embedding_model` columns), so a provider/model change is detectable and the
corpus can be re-embedded instead of silently mixing incompatible vectors.

Retrieval quality depends on embedding queries and documents asymmetrically:
gemini-embedding-2 takes the task as a text prefix ("task: search result |
query: …" vs "title: … | text: …"); OpenAI models use the raw text for both.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Literal

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

Kind = Literal["query", "document"]

# Texts per request. gemini-embedding-2's 8,192-token limit applies per text,
# not per request (verified: 30 × ~500-token texts in one call), so the cap is
# about request size and per-minute quota, not correctness.
_BATCH_SIZE = 32
_MAX_ATTEMPTS = 5
_BASE_BACKOFF_SECONDS = 2.0
_CHARS_PER_TOKEN = 4  # usage estimate when the provider reports none
# ~8k-token limit per text; keep a margin (≈4 chars/token).
_MAX_CHARS_PER_TEXT = 24_000


class EmbeddingError(RuntimeError):
    pass


def model_id() -> str:
    """Identifier stored next to each vector, e.g. 'google/gemini-embedding-2@1536'."""
    return f"{settings.EMBEDDING_PROVIDER}/{settings.EMBEDDING_MODEL}@{settings.EMBEDDING_DIMENSIONS}"


def _format(text: str, kind: Kind, title: str | None) -> str:
    text = (text or "").strip()[:_MAX_CHARS_PER_TEXT] or " "
    if settings.EMBEDDING_PROVIDER == "google" and settings.EMBEDDING_MODEL.startswith("gemini-embedding-2"):
        if kind == "query":
            return f"task: search result | query: {text}"
        return f"title: {(title or 'none').strip()[:200]} | text: {text}"
    return text


# ── Provider clients (lazy, thread-safe singletons) ──────────

_google_client = None
_openai_client = None
_client_lock = threading.Lock()


def _google():
    global _google_client
    if _google_client is None:
        with _client_lock:
            if _google_client is None:
                if not settings.GOOGLE_API_KEY:
                    raise EmbeddingError("GOOGLE_API_KEY is not configured (EMBEDDING_PROVIDER=google)")
                from google import genai
                _google_client = genai.Client(api_key=settings.GOOGLE_API_KEY)
    return _google_client


def _openai():
    global _openai_client
    if _openai_client is None:
        with _client_lock:
            if _openai_client is None:
                if not settings.OPENAI_API_KEY:
                    raise EmbeddingError("OPENAI_API_KEY is not configured (EMBEDDING_PROVIDER=openai)")
                import openai
                _openai_client = openai.AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    return _openai_client


async def _embed_batch(texts: list[str]) -> list[list[float]]:
    dims = settings.EMBEDDING_DIMENSIONS
    if settings.EMBEDDING_PROVIDER == "google":
        from google.genai import types
        # One Content per text: passing a plain list of strings to
        # gemini-embedding-2 yields ONE aggregated (multimodal) embedding.
        result = await _google().aio.models.embed_content(
            model=settings.EMBEDDING_MODEL,
            contents=[types.Content(parts=[types.Part(text=t)]) for t in texts],
            config=types.EmbedContentConfig(output_dimensionality=dims),
        )
        vectors = [list(e.values or []) for e in (result.embeddings or [])]
        # The Gemini API reports no token usage for embeddings — estimate.
        tokens = sum(len(t) for t in texts) // _CHARS_PER_TOKEN + len(texts)
    elif settings.EMBEDDING_PROVIDER == "fake" and settings.FAKE_LLM_ENABLED:
        # Load tests only (EMBEDDING_PROVIDER=fake needs FAKE_LLM_ENABLED): no
        # provider quota in the measurement. Its own model_id keeps these
        # vectors out of real recalls.
        await asyncio.sleep(0.05)
        import hashlib
        vectors = []
        for t in texts:
            seed = hashlib.sha256(t.encode()).digest()
            vectors.append([(seed[i % 32] - 128) / 128 for i in range(dims)])
        tokens = sum(len(t) for t in texts) // _CHARS_PER_TOKEN
    elif settings.EMBEDDING_PROVIDER == "openai":
        result = await _openai().embeddings.create(
            model=settings.EMBEDDING_MODEL, input=texts, dimensions=dims,
        )
        vectors = [list(d.embedding) for d in result.data]
        tokens = result.usage.total_tokens if result.usage else sum(len(t) for t in texts) // _CHARS_PER_TOKEN
    else:
        raise EmbeddingError(f"Unknown EMBEDDING_PROVIDER: {settings.EMBEDDING_PROVIDER}")

    if len(vectors) != len(texts) or any(len(v) != dims for v in vectors):
        raise EmbeddingError(
            f"Embedding shape mismatch: got {len(vectors)} vectors for {len(texts)} texts "
            f"(expected {dims} dims each)"
        )
    from app.core import rag_usage
    rag_usage.record_embedding(tokens)
    return vectors


def is_retryable(exc: Exception) -> bool:
    """Transient provider failure (rate limit, overload, network) — worth a retry.
    Shared by embedding, rerank and contextualization calls."""
    return _is_retryable(exc)


def _is_retryable(exc: Exception) -> bool:
    from app.core.providers.errors import quota_exhausted
    if quota_exhausted(exc):
        return False  # a used-up quota doesn't come back within a retry
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in (408, 429, 500, 502, 503, 504):
        return True
    name = type(exc).__name__
    return name in ("APIConnectionError", "APITimeoutError", "ServerError", "ConnectError", "ReadTimeout")


async def embed(texts: list[str], kind: Kind, titles: list[str | None] | None = None) -> list[list[float]]:
    """Embed *texts* (in order). Raises EmbeddingError on persistent failure."""
    if not texts:
        return []
    titles = titles or [None] * len(texts)
    formatted = [_format(t, kind, title) for t, title in zip(texts, titles)]

    vectors: list[list[float]] = []
    for start in range(0, len(formatted), _BATCH_SIZE):
        batch = formatted[start:start + _BATCH_SIZE]
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                vectors.extend(await _embed_batch(batch))
                break
            except EmbeddingError:
                raise
            except Exception as exc:
                if attempt == _MAX_ATTEMPTS or not _is_retryable(exc):
                    from app.core.metrics import rag_embedding_failures_total
                    rag_embedding_failures_total.labels(kind=kind).inc()
                    raise EmbeddingError(f"Embedding failed: {type(exc).__name__}: {exc}"[:500]) from exc
                delay = _BASE_BACKOFF_SECONDS * (2 ** (attempt - 1))
                logger.warning(
                    "embedding_retry attempt=%d delay=%.0fs err=%s", attempt, delay, type(exc).__name__,
                )
                await asyncio.sleep(delay)
    return vectors


async def embed_query(text: str) -> list[float]:
    return (await embed([text], "query"))[0]
