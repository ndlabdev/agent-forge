import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, Numeric, String, Integer, SmallInteger, Text, ForeignKey, TIMESTAMP, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class BatchRunStatus:
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    # Stopped before its end with items still pending (see stop_reason); it can be resumed.
    STOPPED = "stopped"

    # Items may still be handed out.
    ACTIVE = frozenset({PENDING, RUNNING})


class BatchItemStatus:
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    ERROR = "error"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    # A table row with nothing in the columns its template uses: never run.
    SKIPPED = "skipped"


class BatchRun(Base):
    __tablename__ = "batch_runs"
    __table_args__ = (
        Index("idx_batch_runs_agent_user", "agent_id", "user_id"),
        Index("idx_batch_runs_user_created", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=BatchRunStatus.PENDING, server_default="pending")
    total_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    completed_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    failed_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Rows whose run finished with nothing in its answer (core: batch_runner.nothing_found).
    empty_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Rows left out because they were empty (status skipped, never run).
    skipped_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # What its rows come to so far in credits, fractions and all, and the whole
    # credits taken for them (run_billing.settle_list_row).
    due_credits: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=0, server_default="0")
    charged_credits: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cancelled_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    concurrency: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    # Why it stopped early: "insufficient_credits", "agent_unavailable", "account_inactive".
    stop_reason: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Template mode: the task every row is made from ({{column}}), and the columns in order.
    task_template: Mapped[str | None] = mapped_column(Text, nullable=True)
    columns: Mapped[list | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)


class BatchRunItem(Base):
    __tablename__ = "batch_run_items"
    __table_args__ = (
        Index("idx_batch_items_batch", "batch_id"),
        Index("idx_batch_items_batch_position", "batch_id", "position"),
        Index("idx_batch_items_batch_status", "batch_id", "status"),
        # What the batch sweep reads every minute: the items under way.
        Index("idx_batch_items_running", "run_id", postgresql_where="status = 'running'"),
        Index("idx_batch_items_run", "run_id", postgresql_where="run_id IS NOT NULL"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    batch_id: Mapped[str] = mapped_column(String, ForeignKey("batch_runs.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    task: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    # How often it has been run again ("Retry failed"): each attempt is a run of its own.
    attempt: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    # Template mode: the row (column → value) its task was made from.
    data: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # It succeeded but its answer is empty — every field blank, or no text: "Nothing found".
    empty: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
