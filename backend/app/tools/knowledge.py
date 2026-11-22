"""Agentic RAG tools: search_knowledge and read_document.

Injected by the engine when the agent has knowledge bases attached (never in
the public tool registry). Pre-retrieval only sees the task as written; these
let the model search with its own queries — several times, for multi-part
questions — and read around a passage when it needs more than the chunk.

Both share the run's SourceRegistry so every passage keeps one citation id
(S1, S2, …) across pre-retrieval, searches and reads.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select

from app.core.citations import SourceRegistry, format_sources
from app.tools.base import Tool, ToolResult

logger = logging.getLogger(__name__)

_MAX_RESULTS = 8
_MAX_NEIGHBOURS = 3


def _search_results(sources) -> list[dict]:
    """JSON-safe payload adapters can turn into native citation blocks."""
    return [{"id": s.id, "title": s.title, "content": s.content} for s in sources]


class _KnowledgeTool(Tool):
    _kb_ids: tuple[str, ...] = ()
    _registry: SourceRegistry | None = None

    def set_knowledge_context(self, kb_ids: list[str], registry: SourceRegistry) -> None:
        self._kb_ids = tuple(kb_ids)
        self._registry = registry


class SearchKnowledgeTool(_KnowledgeTool):
    name = "search_knowledge"
    parallel_safe = True  # reads only; its own DB session per call
    description = (
        "Search this agent's knowledge base for passages relevant to a query. Passages already "
        "found for the user's message are in <past_context>: if they answer the question, answer "
        "directly without searching. Search when they are missing or don't cover the question, "
        "and again with different wording or for each part of a multi-part question. Returns "
        "passages with source ids (S1, S2, …) to cite."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "What to look for — a focused question or keywords (names, codes, terms).",
                "minLength": 1,
                "maxLength": 1000,
            },
            "max_results": {
                "type": "integer", "minimum": 1, "maximum": _MAX_RESULTS,
                "description": "Maximum passages to return (default 5).",
            },
        },
        "required": ["query"],
    }

    async def _run(self, query: str = "", max_results: int = 5, **_: Any) -> str | ToolResult:
        from app.core import embeddings, kb
        from app.core.database import AsyncSessionFactory

        query = (query or "").strip()
        if not query:
            return ToolResult(content="search_knowledge requires a non-empty 'query'.", is_error=True)
        if not self._kb_ids or self._registry is None:
            return ToolResult(content="No knowledge base is attached to this agent.", is_error=True)
        n = max(1, min(int(max_results or 5), _MAX_RESULTS))

        try:
            vector = await embeddings.embed_query(query)
        except Exception as exc:
            logger.warning("search_knowledge_embed_failed err=%s", type(exc).__name__)
            return ToolResult(content="Knowledge search is temporarily unavailable.", is_error=True)
        stats: dict[str, Any] = {}
        async with AsyncSessionFactory() as db:
            chunks = await kb.recall_kb(db, list(self._kb_ids), query, vector, n=n, origin="tool", stats=stats)

        sources = [self._registry.add_chunk(c) for c in chunks]
        trace = kb.trace_entry("tool", query, stats, chunks, sources)
        if not chunks:
            return ToolResult(content=(
                "No sufficiently relevant passages found for this query. Try different wording or "
                "more specific terms — or answer without the knowledge base if it doesn't cover this."
            ), metadata={"retrieval": trace})
        return ToolResult(
            content=format_sources(sources),
            metadata={"search_results": _search_results(sources), "retrieval": trace},
        )


class ReadDocumentTool(_KnowledgeTool):
    name = "read_document"
    parallel_safe = True  # reads only; its own DB session per call
    description = (
        "Read the passages around a source returned by search_knowledge (the text just before "
        "and after it in the same document), when the passage alone is not enough."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "source_id": {"type": "string", "description": "A source id such as S2.", "pattern": "^S[0-9]{1,4}$"},
            "before": {"type": "integer", "minimum": 0, "maximum": _MAX_NEIGHBOURS},
            "after": {"type": "integer", "minimum": 0, "maximum": _MAX_NEIGHBOURS},
        },
        "required": ["source_id"],
    }

    async def _run(self, source_id: str = "", before: int = 1, after: int = 1, **_: Any) -> str | ToolResult:
        from app.core.database import AsyncSessionFactory
        from app.core.kb import RetrievedChunk
        from app.models.kb_chunk import KBChunk
        from app.models.kb_document import KBDocument

        if self._registry is None:
            return ToolResult(content="No knowledge base is attached to this agent.", is_error=True)
        source = self._registry.get((source_id or "").strip())
        if source is None or source.doc_id is None or source.chunk_index is None:
            return ToolResult(content=f"Unknown source id '{source_id}'. Use an id from search results.", is_error=True)
        # Defence in depth: the registry only holds this agent's sources.
        if source.kb_id not in self._kb_ids:
            return ToolResult(content="That source is not in this agent's knowledge base.", is_error=True)

        lo = source.chunk_index - max(0, min(int(before or 0), _MAX_NEIGHBOURS))
        hi = source.chunk_index + max(0, min(int(after or 0), _MAX_NEIGHBOURS))
        async with AsyncSessionFactory() as db:
            rows = (
                await db.execute(
                    select(KBChunk.id, KBChunk.content, KBChunk.context, KBChunk.kb_id, KBChunk.doc_id,
                           KBChunk.chunk_index, KBDocument.filename)
                    .join(KBDocument, KBDocument.id == KBChunk.doc_id)
                    .where(KBChunk.doc_id == source.doc_id, KBChunk.chunk_index.between(lo, hi))
                    .order_by(KBChunk.chunk_index)
                )
            ).all()
        if not rows:
            return ToolResult(content="The document is no longer available.", is_error=True)
        sources = [
            self._registry.add_chunk(RetrievedChunk(
                content=r.content, distance=0.0,
                metadata={"chunk_id": r.id, "kb_id": r.kb_id, "doc_id": r.doc_id,
                          "chunk_index": r.chunk_index, "filename": r.filename, "context": r.context},
            ))
            for r in rows
        ]
        return ToolResult(content=format_sources(sources), metadata={"search_results": _search_results(sources)})
