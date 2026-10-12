import uuid

from sqlalchemy import DECIMAL, CheckConstraint, Integer, String, Text, ForeignKey, TIMESTAMP, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base
from app.models.run import RunStatus


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"
    __table_args__ = (
        Index("idx_workflow_runs_workflow_created", "workflow_id", "created_at"),
        Index("idx_workflow_runs_user", "user_id"),
        Index(
            "idx_workflow_runs_active", "status",
            postgresql_where="status IN ('pending', 'running', 'waiting_approval')",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'waiting_approval', 'success', 'error', 'timeout')",
            name="ck_workflow_runs_status_valid",
        ),
        CheckConstraint("total_credits_used >= 0", name="ck_workflow_runs_credits_non_neg"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    workflow_id: Mapped[str] = mapped_column(
        String, ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    input: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=RunStatus.PENDING, server_default="'pending'")
    # The executor this run started with ("legacy" | "langgraph"): a redelivered
    # task continues on it whatever WORKFLOW_ENGINE says now.
    engine: Mapped[str] = mapped_column(String(20), default="legacy", server_default="legacy")
    # The workflow's steps when the run started. A resumed run (after a crash
    # or an approval) follows these, not the workflow as edited since.
    steps: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    current_step: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total_steps: Mapped[int] = mapped_column(Integer, nullable=False)
    result: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    total_credits_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total_cost: Mapped[float] = mapped_column(DECIMAL(10, 6), default=0, server_default="0")
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True))
    completed_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True))
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
