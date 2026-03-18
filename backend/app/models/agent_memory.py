from sqlalchemy import String, Text, ForeignKey, TIMESTAMP, Index, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import uuid

from app.core.database import Base


class AgentMemory(Base):
    __tablename__ = "agent_memories"
    __table_args__ = (
        Index("idx_agent_memories_agent", "agent_id"),
        Index("idx_agent_memories_agent_created", "agent_id", "created_at"),
        Index("idx_agent_memories_run", "run_id", postgresql_where=text("run_id IS NOT NULL")),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    memory_type: Mapped[str] = mapped_column(String(20), default="conversation")
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    embedding_id: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
