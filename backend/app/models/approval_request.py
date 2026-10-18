import uuid
from datetime import datetime

from sqlalchemy import Boolean, String, Integer, Text, ForeignKey, TIMESTAMP, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class ApprovalStatus:
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    __table_args__ = (
        Index("idx_approvals_run", "run_id"),
        Index("idx_approvals_user_pending", "user_id", "status", postgresql_where="status = 'pending'"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    # What waits on the decision: a tool call of the run — or, for a run of a
    # multi-step agent, one of its approval steps (tool_name "pipeline_approval",
    # tool_input = {"message", "agent_name"}).
    run_id: Mapped[str] = mapped_column(String, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    step: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(100), nullable=False)
    tool_input: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=ApprovalStatus.PENDING, server_default="pending")
    decided_by: Mapped[str | None] = mapped_column(String, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    # What the reviewer wrote when rejecting an approval step: handed to the step that is redone.
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The run is of someone who may only use the agent: its managers decide
    # (core/agent_access) — not the person whose run it is.
    for_managers: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # When the "still waiting" reminder was sent (once per request).
    reminded_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=300, server_default="300")
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
