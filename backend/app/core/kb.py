"""Knowledge Base: chunking, storage (Postgres + pgvector) and retrieval."""

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import embeddings
from app.models.kb_chunk import KBChunk
from app.models.kb_document import KBDocument

logger = logging.getLogger(__name__)

_MAX_RECALL = 5
_MAX_CHUNK_CHARS = 800  # Truncate each chunk in prompt


@dataclass
class RetrievedChunk:
    content: str
    # Cosine distance (0 = identical). Lower is more relevant.
    distance: float
    metadata: dict[str, Any] = field(default_factory=dict)


def chunk_text(text: str, chunk_size: int = 2000, overlap: int = 200) -> list[str]:
    """Split text into overlapping chunks.

    Strategy: split on paragraph boundaries first, then sentence boundaries,
    then hard limit. Overlap ensures context continuity between chunks.
    """
    if not text or not text.strip():
        return []

    # Normalize whitespace
    text = text.strip()

    # Split into paragraphs
    paragraphs = re.split(r"\n\s*\n", text)

    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        # If adding this paragraph exceeds chunk_size, finalize current chunk
        if current and len(current) + len(para) + 2 > chunk_size:
            chunks.append(current.strip())
            # Start new chunk with overlap from the end of current
            if overlap > 0 and len(current) > overlap:
                current = current[-overlap:] + "\n\n" + para
            else:
                current = para
        else:
            current = current + "\n\n" + para if current else para

    # Handle remaining text
    if current.strip():
        chunks.append(current.strip())

    # If any chunk is still too large, split by sentences
    final_chunks: list[str] = []
    for chunk in chunks:
        if len(chunk) <= chunk_size:
            final_chunks.append(chunk)
            continue

        sentences = re.split(r"(?<=[.!?])\s+", chunk)
        sub_chunk = ""
        for sentence in sentences:
            if sub_chunk and len(sub_chunk) + len(sentence) + 1 > chunk_size:
                final_chunks.append(sub_chunk.strip())
                if overlap > 0 and len(sub_chunk) > overlap:
                    sub_chunk = sub_chunk[-overlap:] + " " + sentence
                else:
                    sub_chunk = sentence
            else:
                sub_chunk = sub_chunk + " " + sentence if sub_chunk else sentence

        if sub_chunk.strip():
            final_chunks.append(sub_chunk.strip())

    # Final pass: hard-split any remaining oversized chunks
    result: list[str] = []
    for chunk in final_chunks:
        if len(chunk) <= chunk_size:
            result.append(chunk)
        else:
            for i in range(0, len(chunk), chunk_size - overlap):
                result.append(chunk[i : i + chunk_size].strip())

    return [c for c in result if c]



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


async def recall_kb(
    db: AsyncSession, kb_ids: list[str], query_vector: list[float], n: int = _MAX_RECALL,
) -> list[RetrievedChunk]:
    """Nearest chunks across the given knowledge bases (cosine distance)."""
    if not kb_ids or not query_vector:
        return []
    distance = KBChunk.embedding.cosine_distance(query_vector).label("distance")
    rows = (
        await db.execute(
            select(KBChunk.content, KBChunk.kb_id, KBChunk.doc_id, KBChunk.chunk_index,
                   KBDocument.filename, distance)
            .join(KBDocument, KBDocument.id == KBChunk.doc_id)
            .where(KBChunk.kb_id.in_(kb_ids), KBChunk.embedding_model == embeddings.model_id())
            .order_by(distance)
            .limit(n)
        )
    ).all()
    return [
        RetrievedChunk(
            content=r.content,
            distance=float(r.distance),
            metadata={"kb_id": r.kb_id, "doc_id": r.doc_id, "chunk_index": r.chunk_index,
                      "filename": r.filename},
        )
        for r in rows
    ]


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
