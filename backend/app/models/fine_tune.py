import uuid

from sqlalchemy import ForeignKey, Index, Integer, String, Text, TIMESTAMP, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class FineTuneStatus:
    """Fine-tune job status constants."""
    PENDING = "pending"
    VALIDATING = "validating"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"

    ACTIVE = frozenset({PENDING, VALIDATING, RUNNING})
    TERMINAL = frozenset({SUCCEEDED, FAILED, CANCELLED})
    ALL = ACTIVE | TERMINAL


class DatasetStatus:
    DRAFT = "draft"
    READY = "ready"
    ARCHIVED = "archived"

    ALL = frozenset({DRAFT, READY, ARCHIVED})


class FineTuneDataset(Base):
    __tablename__ = "fine_tune_datasets"
    __table_args__ = (
        Index("idx_ft_datasets_agent_user", "agent_id", "user_id", "created_at"),
        Index("idx_ft_datasets_user", "user_id"),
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
    run_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(20), default=DatasetStatus.DRAFT, server_default="draft")

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())


class FineTuneDatasetRun(Base):
    __tablename__ = "fine_tune_dataset_runs"
    __table_args__ = (
        UniqueConstraint("dataset_id", "run_id", name="uq_ft_dataset_run"),
        Index("idx_ft_dataset_runs_dataset", "dataset_id", "created_at"),
        Index("idx_ft_dataset_runs_run", "run_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    dataset_id: Mapped[str] = mapped_column(
        String, ForeignKey("fine_tune_datasets.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[str] = mapped_column(
        String, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())


class FineTuneJob(Base):
    __tablename__ = "fine_tune_jobs"
    __table_args__ = (
        Index("idx_ft_jobs_agent_user", "agent_id", "user_id", "created_at"),
        Index("idx_ft_jobs_user", "user_id"),
        Index("idx_ft_jobs_dataset", "dataset_id"),
        Index(
            "idx_ft_jobs_active", "agent_id", "status",
            postgresql_where="status IN ('pending', 'validating', 'running')",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(
        String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    dataset_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("fine_tune_datasets.id", ondelete="SET NULL"), nullable=True
    )

    openai_job_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    openai_model_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    base_model: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default=FineTuneStatus.PENDING, server_default="pending")
    training_file_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    trained_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    epochs: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    run_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    started_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    completed_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
