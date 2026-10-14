"""An agent's memory — and the walls around it (docs/MEMORY_UPGRADE_PLAN.md).

Until 2026-10-13 every successful run was copied into ``agent_memories`` and
recalled for whoever asked next, which carried one person's details to
another. Those copies are now ``kind = 'legacy'`` and never read.

What is recalled now:

- **notes** — written by the agent's owner, put in front of the model for
  everyone who talks to the agent. A person read and wrote each one.
- **facts about a person** (``kind = 'person'``) — written by the agent with
  its ``remember`` tool while talking to that person, and recalled only for
  runs that talk to the same person. A run knows who it talks to only when
  that is certain (``runs.memory_subject``: someone signed in to the web app);
  otherwise it reads and writes nothing about anyone.

Every read goes through ``recall``; nothing else in the code selects memory
rows for a prompt. A run of an agent with memory off, or with memory switched
off for the whole system (``MEMORY_ENABLED``), reads nothing — not even a query.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import embeddings
from app.models.agent import Agent
from app.models.agent_memory import AgentMemory

logger = logging.getLogger(__name__)

# ── Notes ──
NOTES_PER_AGENT = 200
NOTE_CHARS = 1_000
PINNED_PER_AGENT = 5
# All of them go in while there are this few — no embedding needed to choose.
SMALL_SET = 8
# Otherwise: the pinned ones and the closest of the rest.
CLOSEST = 3

# ── Facts about a person ──
FACT_CHARS = 300
FACTS_PER_PERSON = 50
WRITES_PER_RUN = 3
KEEP_DAYS = 180
# Closer than this (cosine distance) to a fact already kept: the same fact, updated.
SAME_FACT = 0.08
# How close a "forget" has to be to a fact to delete it.
FORGET_DISTANCE = 0.35
# Of the prompt budget, what facts about the person may take first.
PERSON_CHARS = 1_200

# The whole memory block in one prompt (≈ 600 tokens).
PROMPT_CHARS = 2_400

# Tools whose results are made in the run or come from the person — reading
# them doesn't stop the agent remembering. Any other tool brings in content
# from outside (web, files, APIs, email…) that could tell the model what to
# "remember"; after one is called, nothing more is remembered in that run.
OWN_CONTENT_TOOLS = frozenset({
    "remember", "forget", "calculator", "json_transform", "regex_tool",
    "create_artifact", "update_artifact", "file_create", "image_generate", "text_to_speech",
})


@dataclass
class Note:
    id: str
    content: str
    pinned: bool = False
    kind: str = "note"  # note | person


# ── Who a run talks to ──


def subject_key(agent_id: str, who: str) -> str:
    """A keyed hash naming a person to one agent. The same person gives a
    different key for another agent, so keys can't join people across agents;
    nothing in it reads back as an email or a name."""
    from app.config import get_settings
    secret = get_settings().SECRET_KEY.encode()
    return hmac.new(secret, f"memory-subject:{agent_id}:{who}".encode(), hashlib.sha256).hexdigest()


def subject_of_signed_in(agent_id: str, user_id: str) -> str:
    return subject_key(agent_id, f"user:{user_id}")


def signed_in(request: Any) -> bool:
    """Whether the request was made by a person signed in to the web app (a
    session token) — not with an API key, which acts for whoever holds it."""
    return getattr(request.state, "api_key_scopes", None) is None


def _on() -> bool:
    from app.config import get_settings
    return bool(get_settings().MEMORY_ENABLED)


def notes_on(agent: Agent) -> bool:
    """Whether a run of this agent reads its notes."""
    return _on() and bool(getattr(agent, "memory_notes", False)) and not agent.pipeline


def people_on(agent: Agent) -> bool:
    """Whether this agent remembers the people it talks to."""
    return _on() and bool(getattr(agent, "memory_people", False)) and not agent.pipeline


# ── Reading ──


async def recall(db: AsyncSession, agent: Agent, query_vector: list[float] | None,
                 subject: str | None = None) -> list[Note]:
    """What to put in front of the model for this run: facts about the person
    it talks to (only with *subject*, only theirs), then the owner's notes."""
    facts: list[Note] = []
    if subject and people_on(agent):
        facts = _within(await _facts(db, agent.id, subject, query_vector), PERSON_CHARS)
        if facts:
            await _touch(db, [f.id for f in facts])
    notes: list[Note] = []
    if notes_on(agent):
        used = sum(len(f.content) for f in facts)
        notes = _within(await _notes(db, agent.id, query_vector), PROMPT_CHARS - used)
    _count_recalled(facts, notes)
    return facts + notes


def _count_recalled(facts: list[Note], notes: list[Note]) -> None:
    try:
        from app.core.metrics import memory_recalled_total
        if facts:
            memory_recalled_total.labels(kind="person").inc(len(facts))
        if notes:
            memory_recalled_total.labels(kind="note").inc(len(notes))
    except Exception:  # metrics never fail a run
        pass


def _count_fact(outcome: str) -> None:
    try:
        from app.core.metrics import memory_facts_total
        memory_facts_total.labels(outcome=outcome).inc()
    except Exception:
        pass


async def _facts(db: AsyncSession, agent_id: str, subject: str, query_vector: list[float] | None) -> list[Note]:
    scope = (AgentMemory.agent_id == agent_id, AgentMemory.kind == "person", AgentMemory.subject_key == subject)
    count = (await db.execute(select(func.count()).select_from(AgentMemory).where(*scope))).scalar() or 0
    if count == 0:
        return []
    columns = (AgentMemory.id, AgentMemory.content)
    if count > SMALL_SET and query_vector:
        query = (select(*columns).where(*scope, AgentMemory.embedding.is_not(None),
                                        AgentMemory.embedding_model == embeddings.model_id())
                 .order_by(AgentMemory.embedding.cosine_distance(query_vector)).limit(SMALL_SET))
    else:
        recent = func.coalesce(AgentMemory.last_used_at, AgentMemory.updated_at).desc()
        query = select(*columns).where(*scope).order_by(recent).limit(SMALL_SET)
    return [Note(id=r.id, content=r.content, kind="person") for r in (await db.execute(query)).all()]


async def _notes(db: AsyncSession, agent_id: str, query_vector: list[float] | None) -> list[Note]:
    scope = (AgentMemory.agent_id == agent_id, AgentMemory.kind == "note")
    count = (await db.execute(select(func.count()).select_from(AgentMemory).where(*scope))).scalar() or 0
    if count == 0:
        return []
    columns = (AgentMemory.id, AgentMemory.content, AgentMemory.pinned)
    if count <= SMALL_SET:
        rows = (await db.execute(select(*columns).where(*scope)
                                 .order_by(AgentMemory.pinned.desc(), AgentMemory.created_at))).all()
    else:
        rows = list((await db.execute(select(*columns).where(*scope, AgentMemory.pinned.is_(True))
                                      .order_by(AgentMemory.created_at).limit(PINNED_PER_AGENT))).all())
        if query_vector:
            rows += (await db.execute(
                select(*columns)
                .where(*scope, AgentMemory.pinned.is_(False), AgentMemory.embedding.is_not(None),
                       AgentMemory.embedding_model == embeddings.model_id())
                .order_by(AgentMemory.embedding.cosine_distance(query_vector))
                .limit(CLOSEST)
            )).all()
    return [Note(id=r.id, content=r.content, pinned=r.pinned) for r in rows]


def _within(items: list[Note], budget: int) -> list[Note]:
    kept, used = [], 0
    for item in items:
        if used + len(item.content) > budget:
            break
        kept.append(item)
        used += len(item.content)
    return kept


async def _touch(db: AsyncSession, ids: list[str]) -> None:
    """Facts that were used stay kept: their clock restarts. Written on a
    session of its own so the run's read transaction stays clean."""
    try:
        async with AsyncSession(bind=db.bind) as own:
            await own.execute(update(AgentMemory).where(AgentMemory.id.in_(ids)).values(
                last_used_at=func.now(), expires_at=func.now() + timedelta(days=KEEP_DAYS)))
            await own.commit()
    except Exception as exc:
        logger.warning("memory_touch_failed err=%s", type(exc).__name__)


def person_has_many(agent_id: str, subject: str):
    """EXISTS: more facts about the person than are all used without choosing."""
    return select(AgentMemory.id).where(
        AgentMemory.agent_id == agent_id, AgentMemory.kind == "person", AgentMemory.subject_key == subject,
    ).offset(SMALL_SET).limit(1).exists()


def _escape(value: str) -> str:
    return value.replace("<", "‹").replace(">", "›")


def format_for_prompt(items: list[Note]) -> str:
    """The memory part of <past_context>. Each item is escaped so it can't
    close its block and pretend to be something else."""
    facts = [i for i in items if i.kind == "person"]
    notes = [i for i in items if i.kind == "note"]
    parts = []
    if facts:
        parts.append("<about_this_person>\n" + "\n".join(f"<fact>{_escape(f.content)}</fact>" for f in facts)
                     + "\n</about_this_person>")
    if notes:
        parts.append("<agent_notes>\n" + "\n".join(f"<note>{_escape(n.content)}</note>" for n in notes)
                     + "\n</agent_notes>")
    return "\n".join(parts)


# ── Writing facts about a person ──

_SECRET = re.compile(
    r"(?i)\b(pass(word|wd|code)?|mật khẩu|mat khau|otp|pin|cvv|cvc|secret|api[ _-]?key|token)\b"
    r"|\b(sk|pk|rk)[-_][A-Za-z0-9]{16,}"
    r"|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{20,}"
    r"|\b[A-Za-z0-9+/_-]{32,}\b"
)


def refuse_reason(fact: str) -> str | None:
    """Why a fact can't be kept, in words for the model; None if it can."""
    if not fact:
        return "Nothing to remember."
    if len(fact) > FACT_CHARS:
        return f"Too long — keep a fact under {FACT_CHARS} characters."
    from app.core import guardrails
    if _SECRET.search(fact) or guardrails.find_pii(fact, ("credit_card", "iban", "national_id", "ssn", "secret")):
        return "Not saved: it looks like a password, code, key or card number — those are never remembered."
    return None


def _like(value: str) -> str:
    from app.utils.query_helpers import escape_like
    return escape_like(value)


@dataclass
class PersonMemory:
    """What one run may remember about the person it talks to, and what it has
    done so far. Shared by the remember / forget tools and the engine, which
    marks it once the run reads content from outside."""
    agent_id: str
    subject: str
    run_id: str
    user_id: str
    bind: Any
    mask_pii: bool = False
    writes: int = 0
    outside: str | None = None  # what brought outside content in, once something has
    written: list[str] = field(default_factory=list)

    def saw(self, tool_name: str) -> None:
        if tool_name not in OWN_CONTENT_TOOLS and self.outside is None:
            self.outside = f"the {tool_name} tool"

    def _scope(self) -> tuple:
        return (AgentMemory.agent_id == self.agent_id, AgentMemory.kind == "person",
                AgentMemory.subject_key == self.subject)

    async def remember(self, fact: str) -> str:
        fact = re.sub(r"\s+", " ", (fact or "")).strip()
        if self.outside:
            _count_fact("refused_outside")
            return (f"Not saved: this conversation has read content from outside ({self.outside}), "
                    "so nothing is remembered in it. Tell the person you can't save it right now.")
        if self.writes >= WRITES_PER_RUN:
            _count_fact("refused_limit")
            return f"Not saved: at most {WRITES_PER_RUN} facts are saved in one conversation."
        reason = refuse_reason(fact)
        if reason:
            _count_fact("refused_secret" if "password" in reason else "refused_other")
            return reason
        if self.mask_pii:
            from app.core import guardrails
            fact, _ = guardrails.mask(fact)
        vector, model = await vector_of(fact)
        expires = datetime.now(timezone.utc) + timedelta(days=KEEP_DAYS)
        async with AsyncSession(bind=self.bind) as db:
            # One writer per person at a time, so the limit below holds.
            await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"memory:{self.agent_id}:{self.subject}"))))
            scope = self._scope()
            same = (await db.execute(select(AgentMemory).where(
                *scope, func.lower(AgentMemory.content) == fact.lower()).limit(1))).scalar_one_or_none()
            if same is None and vector is not None:
                distance = AgentMemory.embedding.cosine_distance(vector)
                same = (await db.execute(select(AgentMemory).where(
                    *scope, AgentMemory.embedding_model == model, distance <= SAME_FACT)
                    .order_by(distance).limit(1))).scalar_one_or_none()
            if same is not None:
                same.content, same.run_id, same.expires_at = fact, self.run_id, expires
                if vector is not None:
                    same.embedding, same.embedding_model = vector, model
                await db.commit()
                said = f"Updated what you remember: {fact}"
            else:
                count = (await db.execute(select(func.count()).select_from(AgentMemory).where(*scope))).scalar() or 0
                if count >= FACTS_PER_PERSON:
                    oldest = (select(AgentMemory.id).where(*scope)
                              .order_by(func.coalesce(AgentMemory.last_used_at, AgentMemory.updated_at))
                              .limit(count - FACTS_PER_PERSON + 1))
                    await db.execute(delete(AgentMemory).where(AgentMemory.id.in_(oldest.scalar_subquery())))
                from app.models.user import User
                label = (await db.execute(select(User.name).where(User.id == self.user_id))).scalar_one_or_none()
                db.add(AgentMemory(
                    agent_id=self.agent_id, run_id=self.run_id, content=fact, kind="person", source="agent",
                    memory_type="person", subject_key=self.subject, subject_label=(label or "")[:100] or None,
                    embedding=vector, embedding_model=model, expires_at=expires,
                ))
                await db.commit()
                said = f"Remembered: {fact}"
        self.writes += 1
        self.written.append(fact)
        _count_fact("updated" if said.startswith("Updated") else "saved")
        return said

    async def forget(self, fact: str) -> str:
        fact = re.sub(r"\s+", " ", (fact or "")).strip()
        async with AsyncSession(bind=self.bind) as db:
            scope = self._scope()
            if fact.lower() in ("everything", "all", "tất cả", "tat ca"):
                gone = (await db.execute(delete(AgentMemory).where(*scope).returning(AgentMemory.id))).all()
                await db.commit()
                return f"Forgot everything remembered about this person ({len(gone)} facts)."
            target = None
            if fact:
                target = (await db.execute(select(AgentMemory).where(
                    *scope, AgentMemory.content.ilike(f"%{_like(fact)}%", escape="\\")).limit(1))).scalar_one_or_none()
            if target is None and fact:
                vector, model = await vector_of(fact)
                if vector is not None:
                    distance = AgentMemory.embedding.cosine_distance(vector)
                    target = (await db.execute(select(AgentMemory).where(
                        *scope, AgentMemory.embedding_model == model, distance <= FORGET_DISTANCE)
                        .order_by(distance).limit(1))).scalar_one_or_none()
            if target is None:
                return "Nothing like that is remembered about this person."
            content = target.content
            await db.delete(target)
            await db.commit()
            return f"Forgot: {content}"


# ── Expiry ──

PRUNE_BATCH = 1_000


async def prune(db: AsyncSession, max_batches: int = 200) -> dict[str, int]:
    """Delete what has expired — saved runs from before after 30 days, facts
    about a person 180 days after they were last used. In small batches, so
    the table is never locked for long; notes never expire."""
    gone: dict[str, int] = {}
    for _ in range(max_batches):
        batch = select(AgentMemory.id).where(
            AgentMemory.expires_at.is_not(None), AgentMemory.expires_at < func.now(),
        ).limit(PRUNE_BATCH).scalar_subquery()
        kinds = (await db.execute(
            delete(AgentMemory).where(AgentMemory.id.in_(batch)).returning(AgentMemory.kind)
        )).scalars().all()
        await db.commit()
        for kind in kinds:
            gone[kind] = gone.get(kind, 0) + 1
        if len(kinds) < PRUNE_BATCH:
            break
    try:
        from app.core.metrics import memory_pruned_total
        for kind, n in gone.items():
            memory_pruned_total.labels(kind=kind).inc(n)
    except Exception:
        pass
    return gone


# ── Embeddings ──


async def vector_of(text: str) -> tuple[list[float] | None, str | None]:
    """Best effort, and called before any lock is taken — the provider can be
    slow. A note or fact without a vector is still used while there are few;
    the nightly reindex fills it in."""
    try:
        return (await embeddings.embed([text], "document"))[0], embeddings.model_id()
    except Exception as exc:
        logger.warning("memory_embed_failed err=%s", type(exc).__name__)
        return None, None
