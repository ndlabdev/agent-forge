from sqlalchemy import String, ForeignKey, TIMESTAMP, Index, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import uuid

from app.core.database import Base


class OrgInvitation(Base):
    __tablename__ = "org_invitations"
    __table_args__ = (
        Index("idx_org_invitations_token", "token", unique=True),
        Index("idx_org_invitations_org", "org_id"),
        Index("idx_org_invitations_email", "email"),
        Index("idx_org_invitations_org_pending", "org_id", "expires_at", postgresql_where=text("accepted_at IS NULL")),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id: Mapped[str] = mapped_column(String, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="member", server_default="'member'")
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    invited_by: Mapped[str | None] = mapped_column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    expires_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    accepted_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
