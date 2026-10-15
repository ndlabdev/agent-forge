import uuid

from sqlalchemy import ForeignKey, Index, Integer, String, Text, TIMESTAMP, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class WebhookDelivery(Base):
    """One delivery of a webhook callback (a run's end, or a test) and how it
    went. Open deliveries are the queue core/webhooks.py works through:
    pending → sending → done, or retrying (next_attempt_at) → … → failed."""

    __tablename__ = "webhook_deliveries"
    __table_args__ = (
        Index("idx_webhook_deliveries_webhook_created", "webhook_id", "created_at"),
        Index("idx_webhook_deliveries_run", "run_id", postgresql_where=text("run_id IS NOT NULL")),
        Index("idx_webhook_deliveries_success", "webhook_id", "success"),
        Index("idx_webhook_deliveries_open", "state", "next_attempt_at",
              postgresql_where=text("state IN ('pending', 'retrying', 'sending')")),
        Index("idx_webhook_deliveries_created", "created_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    webhook_id: Mapped[str] = mapped_column(
        String, ForeignKey("agent_webhooks.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True
    )
    event: Mapped[str] = mapped_column(String(50), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    success: Mapped[bool] = mapped_column(default=False, server_default="false")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # pending | sending | retrying | done | failed
    state: Mapped[str] = mapped_column(String(12), default="done", server_default="done")
    attempts: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    next_attempt_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    # Where the run came from: api | chat | schedule | batch | webhook | widget | mcp | a2a
    source: Mapped[str | None] = mapped_column(String(12), nullable=True)

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
