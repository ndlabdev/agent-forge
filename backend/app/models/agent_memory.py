from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, CheckConstraint, String, Text, ForeignKey, TIMESTAMP, Index, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import uuid

from app.config import get_settings
from app.core.database import Base

_DIMS = get_settings().EMBEDDING_DIMENSIONS


class AgentMemory(Base):
    __tablename__ = "agent_memories"
    __table_args__ = (
        Index("idx_agent_memories_agent", "agent_id"),
        Index("idx_agent_memories_agent_created", "agent_id", "created_at"),
        Index("idx_agent_memories_run", "run_id", postgresql_where=text("run_id IS NOT NULL")),
        Index("idx_agent_memories_scope", "agent_id", "kind", "subject_key"),
        Index("idx_agent_memories_expires", "expires_at", postgresql_where=text("expires_at IS NOT NULL")),
        CheckConstraint("kind IN ('note', 'person', 'legacy')", name="ck_agent_memories_kind"),
        # A row about a person names who; no other row may (core/memory.py).
        CheckConstraint("(kind = 'person') = (subject_key IS NOT NULL)", name="ck_agent_memories_subject"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    memory_type: Mapped[str] = mapped_column(String(20), default="conversation")
    # note: written by the agent's owner, recalled for everyone.
    # person: about one person, recalled only for that person (subject_key).
    # legacy: a copy of a run from before 2026-10-13 — never recalled.
    # The database default is legacy: a row that doesn't say what it is can't be shared.
    kind: Mapped[str] = mapped_column(String(10), nullable=False, server_default="legacy")
    subject_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    subject_label: Mapped[str | None] = mapped_column(String(100), nullable=True)
    pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    source: Mapped[str] = mapped_column(String(10), nullable=False, server_default="run")
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
    last_used_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    expires_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    # Vector + the model that produced it (NULL until embedded, or when the
    # embedding provider was unavailable at write time). A DB-generated
    # ``search_tsv`` full-text column also exists (not mapped — see KBChunk).
    embedding: Mapped[list[float] | None] = mapped_column(Vector(_DIMS), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
