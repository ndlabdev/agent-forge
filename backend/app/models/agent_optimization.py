import uuid

from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text, TIMESTAMP
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class OptimizationStatus:
    QUEUED = "queued"
    RUNNING = "running"
    READY = "ready"          # results in; waiting for the user
    APPLIED = "applied"
    DISCARDED = "discarded"
    FAILED = "failed"

    ACTIVE = frozenset({QUEUED, RUNNING})


class AgentOptimization(Base):
    """One Auto-Optimize pass over an agent's system prompt (app/core/optimize).

    cases:       the test set it assembled — [{id, kind: fix|keep, source:
                 eval|rating, task, reference?, reason?, assertions?, ...}]
    baseline:    {case_id: {passed, score, detail, output}} for the current prompt
    diagnosis:   {causes: [{title, explanation, cases, hint}], suggestions: [...]}
    candidates:  [{strategy, summary, prompt, edits, dropped, results, fixed,
                 regressed, noise, score}]
    """
    __tablename__ = "agent_optimizations"
    __table_args__ = (
        Index("idx_agent_optimizations_agent", "agent_id", "created_at"),
        Index("idx_agent_optimizations_user", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=OptimizationStatus.QUEUED, server_default="queued")
    phase: Mapped[str | None] = mapped_column(String(20), nullable=True)
    progress: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    base_version: Mapped[int] = mapped_column(Integer, nullable=False)
    base_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    cases: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    baseline: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    diagnosis: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    candidates: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    recommended: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    agent_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    judge_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    optimizer_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    credits_reserved: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    credits_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    applied_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    applied_candidate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    completed_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
