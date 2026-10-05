import uuid
from datetime import datetime

from sqlalchemy import String, Integer, Text, ForeignKey, DECIMAL, TIMESTAMP, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class ChatMessageRole:
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    __table_args__ = (
        Index("idx_chat_sessions_user_agent", "user_id", "agent_id", "updated_at"),
        Index("idx_chat_sessions_agent", "agent_id"),
        Index("idx_chat_sessions_user_recency", "user_id", "last_message_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="New conversation")
    # "mcp" | "a2a" for conversations started from outside (app/interop): kept
    # out of the chat sidebar, continued by the caller's conversation id.
    origin: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Rollups for cheap list rendering (avoid JOIN COUNT/SUM)
    message_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    total_cost: Mapped[float] = mapped_column(DECIMAL(10, 6), default=0, server_default="0", nullable=False)
    last_message_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("idx_chat_messages_session_seq", "session_id", "sequence"),
        Index("idx_chat_messages_run", "run_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id: Mapped[str] = mapped_column(
        String, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False,
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    run_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True,
    )
    attachments: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    # Knowledge sources the answer cites (copied from the run).
    sources: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    cost: Mapped[float] = mapped_column(DECIMAL(10, 6), default=0, server_default="0", nullable=False)
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
