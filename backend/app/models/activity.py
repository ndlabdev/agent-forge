import uuid

from sqlalchemy import ForeignKey, Index, String, TIMESTAMP, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class Activity(Base):
    """A change someone made (docs/ACTIVITY_PLAN.md): in an organization
    (``org_id``), seen by its members; or in their own space (``org_id`` NULL),
    seen only by them."""

    __tablename__ = "activities"
    __table_args__ = (
        Index("idx_activities_org_created", "org_id", "created_at",
              postgresql_using="btree"),
        Index("idx_activities_org_event", "org_id", "event_type"),
        Index("idx_activities_actor", "actor_id"),
        Index("idx_activities_personal", "actor_id", "created_at",
              postgresql_where=text("org_id IS NULL")),
        Index("idx_activities_agent", "agent_id", "created_at",
              postgresql_where=text("agent_id IS NOT NULL")),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    actor_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_id: Mapped[str | None] = mapped_column(String, nullable=True)
    target_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # The agent a change was about (no foreign key: the line outlives the agent).
    agent_id: Mapped[str | None] = mapped_column(String, nullable=True)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
