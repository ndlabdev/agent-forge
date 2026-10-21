import uuid

from sqlalchemy import (
    BigInteger, Boolean, CHAR, ForeignKey, Index, Integer, String, Text, TIMESTAMP,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class PromptTemplate(Base):
    """Reusable system-prompt template — independent of any single agent.

    Header record; the actual prompt body and variables live in
    PromptTemplateVersion rows (one per version, immutable).
    """

    __tablename__ = "prompt_templates"
    __table_args__ = (
        # Name uniqueness: separate scopes for personal (org_id NULL) vs org
        Index(
            "uq_prompts_user_name_personal",
            "user_id", "name",
            unique=True,
            postgresql_where="org_id IS NULL",
        ),
        Index(
            "uq_prompts_org_name",
            "org_id", "name",
            unique=True,
            postgresql_where="org_id IS NOT NULL",
        ),
        # Public marketplace slug — only enforce uniqueness when slug is set
        Index(
            "uq_prompts_slug",
            "slug",
            unique=True,
            postgresql_where="slug IS NOT NULL",
        ),
        # Owner listings (hot path)
        Index(
            "ix_prompts_user_created",
            "user_id", "created_at",
            postgresql_where="is_active = true",
        ),
        Index(
            "ix_prompts_org_created",
            "org_id", "created_at",
            postgresql_where="org_id IS NOT NULL AND is_active = true",
        ),
        # Marketplace listings
        Index(
            "ix_prompts_public_created",
            "created_at",
            postgresql_where="is_public = true AND is_active = true",
        ),
        Index(
            "ix_prompts_public_category",
            "category", "created_at",
            postgresql_where="is_public = true AND is_active = true",
        ),
        # Tag filter on marketplace
        Index(
            "gix_prompts_tags_public",
            "tags",
            postgresql_using="gin",
            postgresql_where="is_public = true",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    org_id: Mapped[str | None] = mapped_column(String, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str | None] = mapped_column(String(120), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, server_default="general")
    tags: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    icon: Mapped[str] = mapped_column(String(50), nullable=False, server_default="i-lucide-file-text")
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    clone_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    use_count: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    published_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class PromptTemplateVersion(Base):
    """Immutable snapshot of a prompt body + variable schema."""

    __tablename__ = "prompt_template_versions"
    __table_args__ = (
        # Sequential version numbering per template
        Index(
            "uq_prompt_versions_template_version",
            "template_id", "version",
            unique=True,
        ),
        # Version history listing
        Index(
            "ix_prompt_versions_template_created",
            "template_id", "created_at",
        ),
        # Finding a version with the same text and variables (an unchanged
        # draft is refused in the API). Not unique: going back to an earlier
        # text is a release of that version, and a draft may repeat one.
        Index("ix_prompt_versions_template_hash", "template_id", "content_hash"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    template_id: Mapped[str] = mapped_column(String, ForeignKey("prompt_templates.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    variables: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    estimated_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    content_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    changelog: Mapped[str | None] = mapped_column(Text, nullable=True)
    # "draft" until released; agents that follow the prompt run its live
    # version (PromptTemplate.current_version), which is always "released".
    # A released version never goes back to draft, so an agent pinned to one
    # always finds it.
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="released")
    created_by: Mapped[str | None] = mapped_column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
