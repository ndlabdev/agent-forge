import uuid

from sqlalchemy import ForeignKey, Index, Integer, String, Text, TIMESTAMP, Float
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.mutable import MutableDict
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class ABTestStatus:
    """A/B test status constants."""
    DRAFT = "draft"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

    ACTIVE = frozenset({DRAFT, RUNNING})
    TERMINAL = frozenset({COMPLETED, FAILED, CANCELLED})
    ALL = ACTIVE | TERMINAL


class ABTest(Base):
    __tablename__ = "ab_tests"
    __table_args__ = (
        Index("idx_ab_tests_agent_user", "agent_id", "user_id", "created_at"),
        Index("idx_ab_tests_user", "user_id"),
        Index(
            "idx_ab_tests_active", "agent_id", "status",
            postgresql_where="status IN ('draft', 'running')",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(
        String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default=ABTestStatus.DRAFT, server_default="draft")
    variant_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    task_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    completed_runs: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total_runs: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_attachments: Mapped[dict | None] = mapped_column(MutableDict.as_mutable(JSONB), nullable=True)

    started_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    completed_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())


class ABTestVariant(Base):
    __tablename__ = "ab_test_variants"
    __table_args__ = (
        Index("idx_ab_variants_test", "test_id", "variant_order"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    test_id: Mapped[str] = mapped_column(
        String, ForeignKey("ab_tests.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    system_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    variant_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    # Aggregated scores (updated after runs complete)
    avg_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_tokens: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_output_length: Mapped[float | None] = mapped_column(Float, nullable=True)
    success_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_runs: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())


class ABTestRun(Base):
    __tablename__ = "ab_test_runs"
    __table_args__ = (
        Index("idx_ab_test_runs_variant", "variant_id", "created_at"),
        Index("idx_ab_test_runs_test", "test_id"),
        Index("idx_ab_test_runs_test_task", "test_id", "task_index"),
        Index("idx_ab_test_runs_run", "run_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    test_id: Mapped[str] = mapped_column(
        String, ForeignKey("ab_tests.id", ondelete="CASCADE"), nullable=False
    )
    variant_id: Mapped[str] = mapped_column(
        String, ForeignKey("ab_test_variants.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[str] = mapped_column(
        String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True
    )
    task_index: Mapped[int] = mapped_column(Integer, nullable=False)
    task_text: Mapped[str] = mapped_column(Text, nullable=False)

    # Scores copied from Run after completion
    status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    total_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_length: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
