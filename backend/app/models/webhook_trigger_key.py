import uuid

from sqlalchemy import ForeignKey, Index, String, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class WebhookTriggerKey(Base):
    """An Idempotency-Key a trigger URL was called with: the run it made, so the
    same key within KEY_HOURS returns that run instead of a second one. A row
    without a run is being made right now (or its request died — taken over
    after a short while)."""
    __tablename__ = "webhook_trigger_keys"
    __table_args__ = (
        Index("idx_webhook_trigger_keys_key", "webhook_id", "key_hash", unique=True),
        Index("idx_webhook_trigger_keys_created", "created_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    webhook_id: Mapped[str] = mapped_column(String, ForeignKey("agent_webhooks.id", ondelete="CASCADE"), nullable=False)
    # SHA-256 of the key (the key itself is the sender's and isn't kept).
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
