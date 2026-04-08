import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, String, TIMESTAMP, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class AgentWidget(Base):
    __tablename__ = "agent_widgets"
    __table_args__ = (
        Index("idx_widgets_agent_user", "agent_id", "user_id"),
        Index("idx_widgets_widget_key", "widget_key", unique=True),
        Index("idx_widgets_active", "widget_key", postgresql_where=text("is_active = true")),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    widget_key: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    allowed_domains: Mapped[list] = mapped_column(JSONB, server_default="[]")
    config: Mapped[dict] = mapped_column(JSONB, server_default='{}')

    total_conversations: Mapped[int] = mapped_column(default=0, server_default="0")
    last_conversation_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
