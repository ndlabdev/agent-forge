"""Knowledge Base: chunking, storage (Postgres + pgvector) and retrieval."""

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import embeddings
from app.models.kb_chunk import KBChunk

logger = logging.getLogger(__name__)

_MAX_RECALL = 5
_MAX_CHUNK_CHARS = 800  # Truncate each chunk in prompt


@dataclass
class RetrievedChunk:
    content: str
    # Cosine distance (0 = identical). Lower is more relevant.
    distance: float
    metadata: dict[str, Any] = field(default_factory=dict)


async def store_chunks(
    db: AsyncSession,
    kb_id: str,
    doc_id: str,
    chunks: list[str],
    *,
    title: str | None = None,
    contexts: list[str | None] | None = None,
) -> int:
    """Embed and store a document's chunks, replacing any previous ones.

    Idempotent per document (re-processing replaces its chunks). The caller
    commits. Raises embeddings.EmbeddingError when the provider fails.
    """
    await db.execute(delete(KBChunk).where(KBChunk.doc_id == doc_id))
    if not chunks:
        return 0
    contexts = contexts or [None] * len(chunks)
    # Context (when present) is embedded with the passage so the vector
    # carries the document-level situation the passage alone lacks.
    to_embed = [f"{ctx}\n\n{chunk}" if ctx else chunk for chunk, ctx in zip(chunks, contexts)]
    vectors = await embeddings.embed(to_embed, "document", titles=[title] * len(chunks))
    model = embeddings.model_id()
    db.add_all([
        KBChunk(
            kb_id=kb_id, doc_id=doc_id, chunk_index=i, content=chunk, context=ctx,
            embedding=vec, embedding_model=model,
        )
        for i, (chunk, ctx, vec) in enumerate(zip(chunks, contexts, vectors))
    ])
    return len(chunks)


# Candidates fetched from each retriever before fusion, and how many fused
# candidates go to the reranker.
_CANDIDATES_PER_RETRIEVER = 50
_RERANK_CANDIDATES = 20
_RRF_K = 60  # standard Reciprocal Rank Fusion constant

# Very common English words carry no retrieval signal in an OR query.
_STOPWORDS = frozenset(
    "a an and are as at be by for from how i in is it of on or that the this to was what when "
    "where which who why will with you your do does did can could should would".split()
)


def _tsquery(text: str) -> str:
    """OR-query of the meaningful terms (letters/digits only — never raw user
    syntax, so to_tsquery can't error on it)."""
    terms: list[str] = []
    for token in re.findall(r"\w+", (text or "").lower()):
        if len(token) < 2 or token in _STOPWORDS or token in terms:
            continue
        terms.append(token)
        if len(terms) == 32:
            break
    return " | ".join(terms)


_HYBRID_SQL = text("""
WITH vec AS (
    SELECT id, row_number() OVER (ORDER BY dist) AS rnk
    FROM (
        SELECT id, embedding <=> CAST(:qv AS vector) AS dist
        FROM kb_chunks
        WHERE kb_id = ANY(:kb_ids) AND embedding_model = :model
        ORDER BY embedding <=> CAST(:qv AS vector)
        LIMIT :k
    ) nearest
),
fts AS (
    SELECT id, row_number() OVER (ORDER BY rank DESC) AS rnk
    FROM (
        SELECT c.id, ts_rank_cd(c.search_tsv, q) AS rank
        FROM kb_chunks c, to_tsquery('simple', f_unaccent(:tsq)) q
        WHERE :tsq <> '' AND c.kb_id = ANY(:kb_ids) AND c.search_tsv @@ q
        ORDER BY rank DESC
        LIMIT :k
    ) matched
),
fused AS (
    SELECT coalesce(vec.id, fts.id) AS id,
           coalesce(1.0 / (:rrf_k + vec.rnk), 0) + coalesce(1.0 / (:rrf_k + fts.rnk), 0) AS rrf,
           fts.id IS NOT NULL AS keyword_hit
    FROM vec FULL OUTER JOIN fts ON vec.id = fts.id
)
SELECT c.id, c.content, c.context, c.kb_id, c.doc_id, c.chunk_index, d.filename,
       f.rrf, f.keyword_hit, c.embedding <=> CAST(:qv AS vector) AS dist
FROM fused f
JOIN kb_chunks c ON c.id = f.id
JOIN kb_documents d ON d.id = c.doc_id
ORDER BY f.rrf DESC
LIMIT :n_candidates
""")


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


async def recall_kb(
    db: AsyncSession,
    kb_ids: list[str],
    query: str,
    query_vector: list[float],
    n: int = _MAX_RECALL,
    *,
    origin: str = "prefetch",
    stats: dict[str, Any] | None = None,
) -> list[RetrievedChunk]:
    """Hybrid retrieval → dedupe → rerank → relevance cutoff.

    Returns at most *n* passages and possibly none: when nothing is relevant
    enough, injecting nothing beats injecting noise. *origin* labels the
    metrics; *stats*, when given, is filled with candidate count, rerank mode
    and latency for the run's retrieval trace.
    """
    if not kb_ids or not query_vector:
        return []
    from app.config import get_settings
    from app.core import rerank as reranker
    from app.core.metrics import rag_rerank_total, rag_retrieval_duration_seconds, rag_retrievals_total
    settings = get_settings()
    started = time.perf_counter()

    def _done(hits: list[RetrievedChunk], candidates: int, rerank: str) -> list[RetrievedChunk]:
        elapsed = time.perf_counter() - started
        rag_retrieval_duration_seconds.labels(origin=origin).observe(elapsed)
        rag_retrievals_total.labels(origin=origin, outcome="hit" if hits else "empty").inc()
        if stats is not None:
            stats.update(candidates=candidates, rerank=rerank, latency_ms=round(elapsed * 1000))
        return hits

    # Filtered HNSW search: keep scanning until enough rows pass the kb_id
    # filter (pgvector 0.8 iterative scans) instead of returning too few.
    await db.execute(text("SET LOCAL hnsw.iterative_scan = 'relaxed_order'"))
    rows = (
        await db.execute(_HYBRID_SQL, {
            "qv": "[" + ",".join(f"{x:.7g}" for x in query_vector) + "]",
            "kb_ids": list(kb_ids),
            "model": embeddings.model_id(),
            "tsq": _tsquery(query),
            "k": _CANDIDATES_PER_RETRIEVER,
            "rrf_k": _RRF_K,
            "n_candidates": _RERANK_CANDIDATES * 2,
        })
    ).all()

    # The same passage uploaded twice (duplicate documents) is one result.
    seen: set[str] = set()
    candidates = []
    for r in rows:
        key = _norm(r.content)
        if key in seen:
            continue
        seen.add(key)
        candidates.append(r)
        if len(candidates) == _RERANK_CANDIDATES:
            break
    if not candidates:
        return _done([], 0, "skipped")

    scores = await reranker.rerank(
        query, [f"{r.context}\n\n{r.content}" if r.context else r.content for r in candidates],
    )
    rerank_outcome = "ok" if scores is not None else ("fallback" if settings.RAG_RERANK_ENABLED else "disabled")
    rag_rerank_total.labels(outcome=rerank_outcome).inc()
    if scores is not None:
        ranked = sorted(zip(candidates, scores), key=lambda pair: pair[1], reverse=True)
        kept = [(r, s) for r, s in ranked if s >= settings.RAG_MIN_RELEVANCE]
    else:
        # No reranker: fall back to semantic distance as the relevance gate.
        kept = [(r, None) for r in candidates if float(r.dist) <= settings.RAG_MAX_VECTOR_DISTANCE]

    return _done([
        RetrievedChunk(
            content=r.content,
            distance=float(r.dist),
            metadata={
                "chunk_id": r.id, "kb_id": r.kb_id, "doc_id": r.doc_id,
                "chunk_index": r.chunk_index, "filename": r.filename,
                "context": r.context, "relevance": score,
                "keyword_hit": bool(r.keyword_hit), "rrf": float(r.rrf),
            },
        )
        for r, score in kept[:n]
    ], len(candidates), rerank_outcome)


def trace_entry(
    origin: str, query: str, stats: dict[str, Any], chunks: list[RetrievedChunk], sources: list,
) -> dict[str, Any]:
    """One retrieval for the run's trace: what was searched, how, and which
    passages (by citation id) came back with their scores."""
    return {
        "origin": origin,
        "query": query[:300],
        **stats,
        "results": [
            {
                "id": src.id,
                "title": src.title,
                "relevance": chunk.metadata.get("relevance"),
                "distance": round(chunk.distance, 4),
                "keyword_hit": chunk.metadata.get("keyword_hit"),
            }
            for chunk, src in zip(chunks, sources)
        ],
    }


def format_kb_for_prompt(chunks: list[RetrievedChunk]) -> str:
    """Format retrieved KB chunks for the <past_context> block."""
    if not chunks:
        return ""

    lines = ["<knowledge_base>"]
    for i, c in enumerate(chunks, 1):
        content = c.content[:_MAX_CHUNK_CHARS]
        if len(c.content) > _MAX_CHUNK_CHARS:
            content += "..."
        lines.append(f'<kb_chunk index="{i}">{content}</kb_chunk>')
    lines.append("</knowledge_base>")
    return "\n".join(lines)


async def delete_kb_chunks(db: AsyncSession, kb_id: str) -> None:
    """Remove every chunk of a knowledge base (KBs are soft-deleted, so the
    FK cascade doesn't fire). Document deletes cascade on their own."""
    await db.execute(delete(KBChunk).where(KBChunk.kb_id == kb_id))
