from sqlalchemy import String, Text, Integer, ForeignKey, TIMESTAMP, Index
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import uuid
from datetime import datetime, timedelta, timezone

from app.core.database import Base


class KBDocumentStatus:
    """Document processing status constants."""
    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    ERROR = "error"

    ACTIVE = frozenset({PENDING, PROCESSING})
    TERMINAL = frozenset({READY, ERROR})

    # The worker is killed at 30 minutes (process_kb_document time_limit):
    # a document still pending or processing well after that has no worker.
    STALE_AFTER_SECONDS = 35 * 60

    @classmethod
    def stuck(cls, status: str, status_at: datetime | None) -> bool:
        """Pending or processing with no worker left on it."""
        return status in cls.ACTIVE and (
            status_at is None
            or status_at < datetime.now(timezone.utc) - timedelta(seconds=cls.STALE_AFTER_SECONDS))


class KBDocument(Base):
    __tablename__ = "kb_documents"
    __table_args__ = (
        Index("idx_kb_doc_kb", "kb_id"),
        Index("idx_kb_doc_status", "kb_id", "status"),
        Index("idx_kb_doc_user", "user_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    kb_id: Mapped[str] = mapped_column(String, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="'pending'")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # When status last changed (a stuck document can be processed again).
    status_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True,
                                                        server_default=func.now())
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
