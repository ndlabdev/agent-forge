import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, TIMESTAMP, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class AgentWebhook(Base):
    __tablename__ = "agent_webhooks"
    __table_args__ = (
        Index("idx_webhooks_agent_user", "agent_id", "user_id"),
        Index("idx_webhooks_trigger_token", "trigger_token", unique=True),
        Index("idx_webhooks_trigger_active", "trigger_token", postgresql_where=text("is_active = true")),
        Index("idx_webhooks_user_id", "user_id"),
    )

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    agent_id: Mapped[str] = mapped_column(
        String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    trigger_token: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    callback_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    callback_secret: Mapped[str | None] = mapped_column(String, nullable=True)
    callback_secret_hint: Mapped[str | None] = mapped_column(String(20), nullable=True)
    events: Mapped[list] = mapped_column(
        JSONB, server_default='["success", "error", "timeout"]'
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_triggered_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    last_callback_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    total_triggers: Mapped[int] = mapped_column(Integer, default=0)
    # Which runs send a callback, by where they came from (core/webhooks.run_source).
    sources: Mapped[list] = mapped_column(
        JSONB, server_default='["api", "batch", "schedule", "webhook", "widget", "mcp", "a2a"]'
    )
    # Deliveries that failed for good in a row; at MAX_FAILED_DELIVERIES the
    # callback pauses (callback_paused_reason) until it is saved again.
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    callback_paused_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now()
    )
