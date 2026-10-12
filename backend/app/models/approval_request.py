import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, String, Integer, Text, ForeignKey, TIMESTAMP, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class ApprovalStatus:
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


WORKFLOW_APPROVAL_TOOL = "workflow_approval"


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    __table_args__ = (
        Index("idx_approvals_run", "run_id"),
        Index("idx_approvals_user_pending", "user_id", "status", postgresql_where="status = 'pending'"),
        Index("idx_approvals_workflow_run", "workflow_run_id", postgresql_where="workflow_run_id IS NOT NULL"),
        CheckConstraint("(run_id IS NULL) <> (workflow_run_id IS NULL)", name="ck_approvals_one_target"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    # What waits on the decision: a tool call of an agent run (run_id, agent_id,
    # tool_name, tool_input) or an approval step of a workflow run
    # (workflow_run_id; tool_name = WORKFLOW_APPROVAL_TOOL, tool_input = {"message": …}).
    run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="CASCADE"), nullable=True)
    workflow_run_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=True
    )
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str | None] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=True)
    step: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(100), nullable=False)
    tool_input: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=ApprovalStatus.PENDING, server_default="pending")
    decided_by: Mapped[str | None] = mapped_column(String, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=300, server_default="300")
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
