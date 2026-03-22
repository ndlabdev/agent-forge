"""Knowledge Base processing: chunking, ChromaDB storage, and retrieval."""

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from app.core.memory import get_chroma_client, compute_embeddings

logger = logging.getLogger(__name__)

_COLLECTION_PREFIX = "kb_"
_MAX_RECALL = 5
_MAX_CHUNK_CHARS = 800  # Truncate each chunk in prompt


@dataclass
class KBChunk:
    content: str
    distance: float
    metadata: dict[str, Any] = field(default_factory=dict)


def kb_collection_name(kb_id: str) -> str:
    """ChromaDB collection name for a knowledge base."""
    return f"{_COLLECTION_PREFIX}{kb_id.replace('-', '_')}"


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


def store_chunks(kb_id: str, doc_id: str, chunks: list[str]) -> int:
    """Store text chunks in ChromaDB. Returns number of chunks stored.

    Runs synchronously — call from Celery task via run_in_executor or directly.
    """
    if not chunks:
        return 0

    try:
        client = get_chroma_client()
        col = client.get_or_create_collection(kb_collection_name(kb_id))

        ids = [f"{doc_id}_{i}" for i in range(len(chunks))]
        metadatas = [{"doc_id": doc_id, "chunk_index": i} for i in range(len(chunks))]

        # ChromaDB has batch limits — add in batches of 100
        batch_size = 100
        for start in range(0, len(chunks), batch_size):
            end = start + batch_size
            batch_docs = chunks[start:end]
            batch_embeddings = compute_embeddings(batch_docs)
            col.add(
                documents=batch_docs,
                embeddings=batch_embeddings,
                ids=ids[start:end],
                metadatas=metadatas[start:end],
            )

        return len(chunks)

    except Exception as exc:
        logger.error("ChromaDB store_chunks failed kb=%s doc=%s: %s", kb_id, doc_id, exc)
        raise


async def recall_kb(kb_ids: list[str], query: str, n: int = _MAX_RECALL) -> list[KBChunk]:
    """Query multiple KB collections and merge results by distance."""
    if not kb_ids:
        return []

    # Pre-compute query embedding once, share across all collections
    query_embedding = await asyncio.get_running_loop().run_in_executor(
        None, lambda: compute_embeddings([query])[0]
    )

    def _query_single(kb_id: str) -> list[KBChunk]:
        """Query a single KB collection. Designed for concurrent execution."""
        try:
            client = get_chroma_client()
            col_name = kb_collection_name(kb_id)
            try:
                col = client.get_collection(col_name)
            except Exception:
                return []  # Collection doesn't exist yet

            results = col.query(query_embeddings=[query_embedding], n_results=n)

            docs = results.get("documents", [[]])[0]
            metas = results.get("metadatas", [[]])[0]
            dists = results.get("distances", [[]])[0]

            return [
                KBChunk(content=doc, distance=dist, metadata={**meta, "kb_id": kb_id})
                for doc, meta, dist in zip(docs, metas, dists)
            ]
        except Exception as exc:
            logger.warning("ChromaDB recall_kb failed kb=%s: %s", kb_id, exc)
            return []

    try:
        loop = asyncio.get_running_loop()
        # Query all KB collections concurrently
        chunk_lists = await asyncio.gather(
            *(loop.run_in_executor(None, _query_single, kb_id) for kb_id in kb_ids)
        )
        all_chunks = [c for chunks in chunk_lists for c in chunks]
        # Sort by distance (lower = more relevant), return top n
        all_chunks.sort(key=lambda c: c.distance)
        return all_chunks[:n]
    except Exception as exc:
        logger.error("recall_kb failed: %s", exc)
        return []


def format_kb_for_prompt(chunks: list[KBChunk]) -> str:
    """Format KB chunks for injection into system prompt."""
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


def delete_kb_collection(kb_id: str) -> None:
    """Delete an entire KB collection from ChromaDB."""
    try:
        client = get_chroma_client()
        col_name = kb_collection_name(kb_id)
        client.delete_collection(col_name)
        logger.info("Deleted ChromaDB collection %s", col_name)
    except Exception as exc:
        logger.warning("Failed to delete ChromaDB collection kb=%s: %s", kb_id, exc)


def delete_document_chunks(kb_id: str, doc_id: str) -> None:
    """Remove all chunks for a specific document from the KB collection."""
    try:
        client = get_chroma_client()
        col_name = kb_collection_name(kb_id)
        try:
            col = client.get_collection(col_name)
        except Exception:
            return

        col.delete(where={"doc_id": doc_id})
        logger.info("Deleted chunks for doc=%s from kb=%s", doc_id, kb_id)
    except Exception as exc:
        logger.warning("Failed to delete document chunks doc=%s kb=%s: %s", doc_id, kb_id, exc)
