"""Contextual retrieval: a short situating context for each chunk, at ingest.

A chunk like "Revenue grew 3% over the previous quarter" is unsearchable on
its own — which company, which quarter? Before embedding/indexing, a cheap
model writes one or two sentences placing the chunk in its document; the
context is embedded and full-text indexed together with the chunk.

Cost is bounded per chunk regardless of document size: the model sees the
document's opening (what the document is) plus a window around the chunk
(where it sits), not the whole document. Runs on the platform key (never
billed to the user). Best-effort: any failure leaves the context to the
heading path alone, so ingestion never fails because of it.
"""

from __future__ import annotations

import asyncio
import logging

from app.config import get_settings
from app.core.chunking import Chunk

logger = logging.getLogger(__name__)
settings = get_settings()

_HEAD_CHARS = 3_000
_WINDOW_CHARS = 3_000
_MAX_CONTEXT_CHARS = 400
_CONCURRENCY = 4
# Ingest runs in the background, so rate limits get a patient backoff.
_MAX_ATTEMPTS = 4
_BASE_BACKOFF_SECONDS = 4.0

_SYSTEM = (
    "You write retrieval context. Given the opening of a document, an excerpt around a chunk, "
    "and the chunk itself, write one or two short sentences that situate the chunk within the "
    "document (what the document is, which part) and name EVERY topic the chunk covers — a chunk "
    "often spans several sections (e.g. 'work experience at X and education at Y'), and a topic "
    "left out cannot be found by search. Use the document's language. Reply with the context only."
)


def _window(document: str, chunk_text: str) -> str:
    """Text around the chunk's first occurrence (or the start if not found)."""
    probe = chunk_text[:200]
    at = document.find(probe) if probe else -1
    if at < 0:
        return document[:_WINDOW_CHARS]
    start = max(0, at - _WINDOW_CHARS // 2)
    return document[start:start + _WINDOW_CHARS + len(chunk_text)]


async def _one(document: str, chunk: Chunk, title: str | None, sem: asyncio.Semaphore) -> str | None:
    from app.core import llm_router

    prompt = (
        f"<document title=\"{(title or 'untitled')[:200]}\">\n{document[:_HEAD_CHARS]}\n</document>\n\n"
        f"<excerpt>\n{_window(document, chunk.text)}\n</excerpt>\n\n"
        f"<chunk>\n{chunk.text}\n</chunk>"
    )
    from app.core.embeddings import is_retryable

    resp = None
    async with sem:
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                resp = await llm_router.call_llm(
                    model=settings.RAG_HELPER_MODEL,
                    system_prompt=_SYSTEM,
                    messages=[{"role": "user", "content": prompt}],
                    # Headroom for models that reason before answering.
                    max_tokens=1024,
                )
                break
            except Exception as exc:
                if attempt < _MAX_ATTEMPTS and is_retryable(exc):
                    await asyncio.sleep(_BASE_BACKOFF_SECONDS * (2 ** (attempt - 1)))
                    continue
                logger.debug("contextualize_failed err=%s", type(exc).__name__)
                return None
    from app.core import rag_usage
    rag_usage.record_llm(
        "contextualize", settings.RAG_HELPER_MODEL,
        getattr(resp, "input_tokens", 0) or 0, getattr(resp, "output_tokens", 0) or 0,
    )
    text = " ".join((resp.text or "").split())
    return text[:_MAX_CONTEXT_CHARS] or None


async def contextualize(document: str, chunks: list[Chunk], *, title: str | None = None) -> list[str | None]:
    """One context string per chunk (same order). Always includes the heading
    path when there is one; adds the model's situating sentence when enabled."""
    llm_contexts: list[str | None] = [None] * len(chunks)
    if settings.RAG_CONTEXTUAL_RETRIEVAL and chunks:
        limit = min(len(chunks), settings.RAG_CONTEXT_MAX_CHUNKS_PER_DOC)
        sem = asyncio.Semaphore(_CONCURRENCY)
        llm_contexts[:limit] = await asyncio.gather(
            *(_one(document, c, title, sem) for c in chunks[:limit])
        )
        failed = sum(1 for c in llm_contexts[:limit] if c is None)
        if failed:
            logger.warning("contextualize_partial chunks=%d failed=%d", limit, failed)

    contexts: list[str | None] = []
    for chunk, llm_ctx in zip(chunks, llm_contexts):
        parts = []
        if chunk.section:
            parts.append(f"Section: {chunk.section}.")
        if llm_ctx:
            parts.append(llm_ctx)
        contexts.append(" ".join(parts) or None)
    return contexts
