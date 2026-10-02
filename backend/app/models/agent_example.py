import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, ForeignKey, Index, String, Text, TIMESTAMP, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.config import get_settings
from app.core.database import Base

_DIMS = get_settings().EMBEDDING_DIMENSIONS


class AgentExampleSource:
    RUN = "run"


class AgentExample(Base):
    """A curated past run the agent learns from (dynamic few-shot).

    Replaces fine-tuning's "learn from your best runs": when a new task is
    similar to an example's task, the example (task → approach → answer) is
    shown to the model — on any provider, effective immediately.
    """

    __tablename__ = "agent_examples"
    __table_args__ = (
        Index("idx_agent_examples_agent", "agent_id", "created_at"),
        Index(
            "uq_agent_examples_agent_run", "agent_id", "run_id",
            unique=True, postgresql_where=text("run_id IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    task: Mapped[str] = mapped_column(Text, nullable=False)
    # Condensed tool trajectory ("how it was done"); NULL when no tools ran.
    approach: Mapped[str | None] = mapped_column(Text, nullable=True)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default=AgentExampleSource.RUN)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    embedding: Mapped[list[float] | None] = mapped_column(Vector(_DIMS), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
