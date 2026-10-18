from sqlalchemy import CheckConstraint, String, ForeignKey, TIMESTAMP, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import uuid

from app.core.database import Base


class AgentAssignment(Base):
    __tablename__ = "agent_assignments"
    __table_args__ = (
        UniqueConstraint("org_id", "agent_id", "user_id", name="uq_agent_assignments"),
        Index("idx_agent_assignments_agent", "agent_id"),
        Index("idx_agent_assignments_user", "user_id"),
        Index("idx_agent_assignments_org_user", "org_id", "user_id"),
        CheckConstraint("level IN ('use', 'automate', 'manage')", name="ck_agent_assignments_level"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id: Mapped[str] = mapped_column(String, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # How far it is shared (core/agent_access.Access): use — run and chat;
    # automate — also schedules, webhooks, widgets; manage — also its settings.
    level: Mapped[str] = mapped_column(String(10), nullable=False, default="automate", server_default="automate")
    # Who shared it (None: before 2026-10-18, or by the migration for its maker).
    shared_by: Mapped[str | None] = mapped_column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    assigned_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
