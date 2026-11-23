import uuid

from sqlalchemy import TIMESTAMP, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class RunSharedState(Base):
    """A note shared by the agents of one delegation tree — the coordinator and
    its sub-agents (tools/shared_state.py). Keyed by the tree's root run; goes
    with it.

    version: 1 when written first, +1 on every write — a writer that read
             version N can ask for its write to apply only if it is still N.
    """
    __tablename__ = "run_shared_state"
    __table_args__ = (Index("idx_run_shared_state_key", "root_run_id", "key", unique=True),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    root_run_id: Mapped[str] = mapped_column(String, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    written_by_run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="SET NULL"),
                                                          nullable=True)
    written_by_agent: Mapped[str | None] = mapped_column(String(200), nullable=True)
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(),
                                                  onupdate=func.now())
