"""Audit log for the model lifecycle Celery tasks.

Captures structured events so an admin can review the history of catalog
changes without scraping logs / Sentry. Read-mostly: writes happen at
most a few times per day from the health-check / catalog-poll tasks.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Index, String, TIMESTAMP
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class ModelLifecycleEvent(Base):
    __tablename__ = "model_lifecycle_events"
    __table_args__ = (
        Index("idx_mle_created", "created_at"),
        Index("idx_mle_event_type", "event_type", "created_at"),
    )

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4()),
    )
    # event_type values (one of):
    #   run_started, run_completed, fetch_failed, threshold_aborted,
    #   model_deprecated, model_new_detected
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(30), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="info")
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(
        TIMESTAMP(timezone=True), server_default=func.now(),
    )
