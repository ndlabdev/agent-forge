import asyncio
import logging
import threading
from dataclasses import dataclass, field
from typing import Any

import chromadb
import openai

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_COLLECTION_PREFIX = "agent_"
_MAX_RECALL = 3
_MAX_MEMORY_CHARS = 500  # Truncate each memory in prompt to limit token waste

_chroma_client = None
_chroma_lock = threading.Lock()
_openai_client = None
_openai_lock = threading.Lock()

_EMBEDDING_MODEL = "text-embedding-3-small"


@dataclass
class Memory:
    content: str
    run_id: str
    distance: float
    metadata: dict[str, Any] = field(default_factory=dict)


def get_chroma_client():
    global _chroma_client
    if _chroma_client is None:
        with _chroma_lock:
            if _chroma_client is None:
                _chroma_client = chromadb.HttpClient(
                    host=settings.CHROMA_HOST,
                    port=settings.CHROMA_PORT,
                )
    return _chroma_client


def _get_openai_client() -> openai.OpenAI:
    global _openai_client
    if _openai_client is None:
        with _openai_lock:
            if _openai_client is None:
                _openai_client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)
    return _openai_client


def compute_embeddings(texts: list[str]) -> list[list[float]]:
    """Compute embeddings via OpenAI API. Used by both memory and KB modules."""
    client = _get_openai_client()
    response = client.embeddings.create(input=texts, model=_EMBEDDING_MODEL)
    return [item.embedding for item in response.data]


def collection_name(agent_id: str) -> str:
    # ChromaDB collection names: 3-63 chars, alphanumeric + underscore/hyphen
    return f"{_COLLECTION_PREFIX}{agent_id.replace('-', '_')}"


async def recall(agent_id: str, query: str, n: int = _MAX_RECALL) -> list[Memory]:
    """
    Retrieve the most relevant past memories for this agent based on query.
    Returns [] if no memories exist or ChromaDB is unavailable.
    """
    def _query() -> list[Memory]:
        try:
            client = get_chroma_client()
            col_name = collection_name(agent_id)

            try:
                col = client.get_collection(col_name)
            except Exception:
                return []  # No memories stored yet

            count = col.count()
            if count == 0:
                return []

            query_embedding = compute_embeddings([query])[0]
            results = col.query(
                query_embeddings=[query_embedding],
                n_results=min(n, count),
            )

            memories = []
            docs = results.get("documents", [[]])[0]
            metas = results.get("metadatas", [[]])[0]
            dists = results.get("distances", [[]])[0]

            for doc, meta, dist in zip(docs, metas, dists):
                memories.append(Memory(
                    content=doc,
                    run_id=meta.get("run_id", ""),
                    distance=dist,
                    metadata=meta,
                ))
            return memories

        except ConnectionError as exc:
            logger.error("ChromaDB connection failed: %s", exc)
            return []
        except Exception as exc:
            logger.warning("ChromaDB recall failed: %s", exc)
            return []

    return await asyncio.get_running_loop().run_in_executor(None, _query)


async def store(agent_id: str, run_id: str, task: str, result: str) -> str | None:
    """
    Store a run's task + result as a searchable memory.
    Returns the embedding_id (= run_id) on success, None on failure.
    """
    content = f"Task: {task}\n\nResult: {result}"

    def _store() -> str | None:
        try:
            client = get_chroma_client()
            col = client.get_or_create_collection(collection_name(agent_id))
            embedding = compute_embeddings([content])[0]
            col.add(
                documents=[content],
                embeddings=[embedding],
                ids=[run_id],
                metadatas=[{"run_id": run_id, "agent_id": agent_id}],
            )
            return run_id
        except ConnectionError as exc:
            logger.error("ChromaDB connection failed: %s", exc)
            return None
        except Exception as exc:
            logger.warning("ChromaDB store failed: %s", exc)
            return None

    return await asyncio.get_running_loop().run_in_executor(None, _store)


def format_for_prompt(memories: list[Memory]) -> str:
    """Format recalled memories to inject into system prompt.

    Uses XML-style delimiters to prevent prompt injection from memory content.
    """
    if not memories:
        return ""
    lines = ["<past_experience>"]
    for i, m in enumerate(memories, 1):
        content = m.content[:_MAX_MEMORY_CHARS]
        if len(m.content) > _MAX_MEMORY_CHARS:
            content += "..."
        lines.append(f"<memory index=\"{i}\">{content}</memory>")
    lines.append("</past_experience>")
    return "\n".join(lines)
