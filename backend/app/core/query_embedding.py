"""The run's question embedding, early and once.

Recalling memories, examples and knowledge needs the question embedded — an
embedding API call of ~0.4–0.7 s that used to start only after the worker
had loaded everything, right on the path to the first token. Here:

- `prewarm()`: the API starts it as soon as the message arrives (fire and
  forget), so it overlaps saving the message, dispatching the task, the
  queue and the worker's loading;
- `get()`: the engine takes the result — waiting briefly if the API's call
  is still in flight, computing it itself otherwise;
- results are kept in Redis (key = hash of embedding model + text, 10 min),
  so a repeated question (FAQ, widgets) isn't embedded again;
- `has_recall_sources()`: an agent with nothing to recall (no memories, no
  examples, no knowledge base) skips the embedding altogether.

Only the hash of the text is stored as the key, the vector as the value —
never the text. Guardrails "hide" agents are not prewarmed: the engine
embeds the labelled text, never the raw one.
"""

from __future__ import annotations

import array
import asyncio
import base64
import hashlib
import logging
import time

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import embeddings

logger = logging.getLogger(__name__)

TTL_SECONDS = 600
PENDING_TTL_SECONDS = 30
WAIT_SECONDS = 3.0      # how long the engine waits for an in-flight prewarm
_PENDING = "pending"

# Fire-and-forget prewarm tasks (kept referenced until done).
_background: set[asyncio.Task] = set()


def _key(text: str) -> str:
    digest = hashlib.sha256(f"{embeddings.model_id()}\n{text}".encode()).hexdigest()
    return f"qemb:{digest}"


def _encode(vector: list[float]) -> str:
    return base64.b64encode(array.array("f", vector).tobytes()).decode()


def _decode(value: str) -> list[float]:
    return array.array("f", base64.b64decode(value)).tolist()


async def _redis():
    from app.core.redis_client import get_redis
    return await get_redis()


async def get(text: str) -> list[float]:
    """The embedding of *text* (a query). Raises like embeddings.embed_query."""
    try:
        r = await _redis()
        key = _key(text)
        value = await r.get(key)
        deadline = time.monotonic() + WAIT_SECONDS
        while value == _PENDING and time.monotonic() < deadline:
            await asyncio.sleep(0.03)
            value = await r.get(key)
        if value and value != _PENDING:
            return _decode(value)
    except Exception:  # the cache is an optimisation — never a failure
        logger.debug("query_embedding_cache_unavailable", exc_info=True)
        r = None
    vector = await embeddings.embed_query(text)
    if r is not None:
        try:
            await r.set(_key(text), _encode(vector), ex=TTL_SECONDS)
        except Exception:
            pass
    return vector


async def _prewarm(text: str) -> None:
    r = await _redis()
    key = _key(text)
    if not await r.set(key, _PENDING, nx=True, ex=PENDING_TTL_SECONDS):
        return  # cached already, or being computed
    try:
        vector = await embeddings.embed_query(text)
        await r.set(key, _encode(vector), ex=TTL_SECONDS)
    except Exception:
        # Let the worker compute it itself instead of waiting for a marker.
        try:
            if await r.get(key) == _PENDING:
                await r.delete(key)
        except Exception:
            pass
        logger.debug("query_embedding_prewarm_failed", exc_info=True)


def prewarm(text: str) -> None:
    """Start embedding *text* in the background (API side). Never raises."""
    try:
        task = asyncio.get_running_loop().create_task(_prewarm(text))
    except RuntimeError:
        return
    _background.add(task)
    task.add_done_callback(_background.discard)


async def has_recall_sources(db: AsyncSession, agent_id: str, kb_ids: list[str] | None = None,
                             notes: bool = False, person: str | None = None) -> bool:
    """Whether recall could find anything: examples embedded with the
    current model, a knowledge base, or (with *notes*: the agent's notes are
    on) more notes than are all used without choosing. One cheap query."""
    if kb_ids:
        return True
    from app.models.agent_example import AgentExample
    from app.models.agent_knowledge_base import AgentKnowledgeBase
    model = embeddings.model_id()
    found = (
        exists().where(AgentExample.agent_id == agent_id, AgentExample.is_active.is_(True),
                       AgentExample.embedding.is_not(None), AgentExample.embedding_model == model)
        | exists().where(AgentKnowledgeBase.agent_id == agent_id)
    )
    if notes:
        from app.core.memory import SMALL_SET
        from app.models.agent_memory import AgentMemory
        found = found | exists(select(AgentMemory.id).where(
            AgentMemory.agent_id == agent_id, AgentMemory.kind == "note").offset(SMALL_SET).limit(1))
    if person:
        from app.core.memory import person_has_many
        found = found | person_has_many(agent_id, person)
    stmt = select(found)
    return bool((await db.execute(stmt)).scalar())
