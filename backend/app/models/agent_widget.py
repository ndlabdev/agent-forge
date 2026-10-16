import uuid
from datetime import datetime

from sqlalchemy import Boolean, Date, ForeignKey, Index, Integer, String, TIMESTAMP, text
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

    # Action tools (beyond the read-only ones) visitors may make the agent use.
    visitor_tools: Mapped[list] = mapped_column(JSONB, server_default="[]", default=list)
    # Messages a day across all visitors (core/widgets.py).
    daily_limit: Mapped[int] = mapped_column(Integer, default=500, server_default="500")

    # Messages sent through the widget (the column predates conversations).
    total_conversations: Mapped[int] = mapped_column(default=0, server_default="0")
    last_conversation_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())


class WidgetUsage(Base):
    """Messages a widget took on one day (UTC) — counted in the database so the
    daily cap holds across processes and restarts."""
    __tablename__ = "widget_usage"

    widget_id: Mapped[str] = mapped_column(String, ForeignKey("agent_widgets.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[datetime] = mapped_column(Date, primary_key=True)
    messages: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # 0: not told yet · 80: told at 80% · 100: told at the cap.
    notified: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
