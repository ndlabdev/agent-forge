"""Listwise reranking of retrieval candidates with a cheap LLM.

Hybrid search finds candidates; the reranker decides which are actually
relevant to *this* query, so the prompt gets only passages that help — and
nothing at all when none do. One call scores every candidate (0–10).

Pluggable: `rerank()` is the only entry point. A dedicated reranker API
(Cohere / Voyage) can replace the LLM call without touching callers.
Returns None when disabled or on any failure; callers then fall back to a
vector-distance cutoff.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_PASSAGE_CHARS = 700
# A run waits on this call, so a rate limit gets one quick retry, not a backoff ladder.
_RETRY_DELAY_SECONDS = 1.5

_SYSTEM = (
    "You judge search results. For the QUERY, score each numbered PASSAGE from 0 to 10 for how "
    "useful it is for answering the query (10 = directly answers it, 0 = unrelated). "
    'Respond with ONLY a JSON object: {"scores": [<one number per passage, in order>]}.'
)


def _max_tokens(n: int) -> int:
    # The JSON itself is ~6 tokens per score, but current models may spend
    # output tokens on (hidden) reasoning first — a tight cap yields an empty
    # answer. Generous headroom; the reply stays short.
    return 1024 + 8 * n


def _parse(text: str, n: int) -> list[float] | None:
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        return None
    try:
        scores = json.loads(match.group(0)).get("scores")
    except (ValueError, AttributeError):
        return None
    if not isinstance(scores, list) or len(scores) != n:
        return None
    try:
        return [min(max(float(s), 0.0), 10.0) / 10.0 for s in scores]
    except (TypeError, ValueError):
        return None


async def rerank(query: str, passages: list[str]) -> list[float] | None:
    """Relevance in [0, 1] per passage (same order), or None if unavailable."""
    if not settings.RAG_RERANK_ENABLED or not passages:
        return None
    from app.core import llm_router

    numbered = "\n\n".join(
        f"[{i}] {' '.join(p.split())[:_PASSAGE_CHARS]}" for i, p in enumerate(passages, 1)
    )
    from app.core.embeddings import is_retryable

    request = dict(
        model=settings.RAG_HELPER_MODEL,
        system_prompt=_SYSTEM,
        messages=[{"role": "user", "content": f"QUERY: {query[:2000]}\n\nPASSAGES:\n{numbered}"}],
        max_tokens=_max_tokens(len(passages)),
    )
    resp = None
    for attempt in (1, 2):
        try:
            resp = await llm_router.call_llm(**request)
            break
        except Exception as exc:
            if attempt == 1 and is_retryable(exc):
                await asyncio.sleep(_RETRY_DELAY_SECONDS)
                continue
            logger.warning("rerank_failed err=%s", type(exc).__name__)
            return None
    from app.core import rag_usage
    rag_usage.record_llm(
        "rerank", settings.RAG_HELPER_MODEL,
        getattr(resp, "input_tokens", 0) or 0, getattr(resp, "output_tokens", 0) or 0,
    )
    scores = _parse(resp.text, len(passages))
    if scores is None:
        logger.warning("rerank_unparseable passages=%d", len(passages))
    return scores
