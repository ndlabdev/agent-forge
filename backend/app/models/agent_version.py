from sqlalchemy import String, Boolean, Integer, Text, ForeignKey, DECIMAL, TIMESTAMP, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import uuid

from app.core.database import Base


class AgentVersion(Base):
    __tablename__ = "agent_versions"
    __table_args__ = (
        Index("idx_agent_versions_agent_version", "agent_id", "version", unique=True),
        Index("idx_agent_versions_agent_created", "agent_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    model_preference: Mapped[str] = mapped_column(String(50), nullable=False)
    tools: Mapped[list] = mapped_column(JSONB, default=list)
    max_steps: Mapped[int] = mapped_column(Integer, nullable=False)
    max_budget: Mapped[float] = mapped_column(DECIMAL(10, 4), nullable=False)
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # A multi-step agent's steps at this version. NULL for a single-step agent —
    # and for versions of multi-step agents saved before steps were versioned.
    pipeline: Mapped[list | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    # What a version keeps besides the columns above (core/agent_history.py:
    # SETTINGS_FIELDS). NULL for a version saved before these were kept.
    settings: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
