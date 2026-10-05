import uuid

from sqlalchemy import ForeignKey, Index, Integer, String, TIMESTAMP
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class Artifact(Base):
    """One version of an agent-made artifact (app/core/artifacts.py).

    root_id:     id of version 1 — every version of one artifact shares it
    spec:        validated content, by type — chart {kind, labels, series, unit, ...},
                 table {columns, rows}, diagram {syntax, code}, document {markdown}, html {html}
    data_check:  {status, checked, grounded, missing[]} — numbers matched against the run's evidence
    warnings:    plausibility notes for the reader (e.g. shares that don't add up to 100%)
    sources:     [S#] ids of the run's sources the agent cited for it
    """
    __tablename__ = "artifacts"
    __table_args__ = (
        Index("idx_artifacts_run", "run_id", "created_at"),
        Index("idx_artifacts_root", "root_id", "version", unique=True),
        Index("idx_artifacts_user", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    root_id: Mapped[str] = mapped_column(String, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="CASCADE"), nullable=True)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    spec: Mapped[dict] = mapped_column(JSONB, nullable=False)
    data_check: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    warnings: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    sources: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
