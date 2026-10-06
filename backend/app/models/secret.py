from sqlalchemy import String, Boolean, ForeignKey, TIMESTAMP, Index, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import uuid

from app.core.database import Base


class Secret(Base):
    __tablename__ = "secrets"
    __table_args__ = (
        Index(
            "idx_secrets_user_name_personal",
            "user_id", "name",
            unique=True,
            postgresql_where="org_id IS NULL",
        ),
        Index(
            "idx_secrets_org_name",
            "org_id", "name",
            unique=True,
            postgresql_where="org_id IS NOT NULL",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    org_id: Mapped[str | None] = mapped_column(String, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    encrypted_value: Mapped[str] = mapped_column(Text, nullable=False)
    # Sites where the Browser Agent may type this secret (hostnames; a host
    # also covers its subdomains). None / empty: the browser can't use it.
    browser_domains: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    last_used_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
