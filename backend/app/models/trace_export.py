from sqlalchemy import Boolean, ForeignKey, String, Text, TIMESTAMP
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import uuid

from app.core.database import Base


class TraceExport(Base):
    """Where a user's run traces are sent (OTLP/HTTP JSON — core/tracing.py)."""
    __tablename__ = "trace_exports"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # Full OTLP/HTTP traces URL (…/v1/traces).
    endpoint: Mapped[str] = mapped_column(String(500), nullable=False)
    # {"Header-Name": "value"} as AES-GCM ciphertext (utils.crypto) — never returned by the API.
    headers_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    header_names: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    # Send prompts, answers and tool arguments/results (off: timings, tokens, cost, status only).
    include_content: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    last_status: Mapped[str | None] = mapped_column(String(20), nullable=True)  # "ok" | "error"
    last_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    last_export_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
