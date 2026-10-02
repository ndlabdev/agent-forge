import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Index, Integer, String, Text, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.config import get_settings
from app.core.database import Base

_DIMS = get_settings().EMBEDDING_DIMENSIONS


class KBChunk(Base):
    """One retrievable passage of a knowledge-base document.

    Also has a DB-generated ``search_tsv`` column (full-text index over
    context + content, accent-insensitive) that is deliberately NOT mapped
    here: it is maintained by Postgres and only read in retrieval SQL.
    """

    __tablename__ = "kb_chunks"
    __table_args__ = (
        Index("idx_kb_chunks_kb", "kb_id"),
        Index("uq_kb_chunks_doc_index", "doc_id", "chunk_index", unique=True),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    kb_id: Mapped[str] = mapped_column(String, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    doc_id: Mapped[str] = mapped_column(String, ForeignKey("kb_documents.id", ondelete="CASCADE"), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # Short situating context generated at ingest (contextual retrieval);
    # embedded and indexed together with the content.
    context: Mapped[str | None] = mapped_column(Text, nullable=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(_DIMS), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
