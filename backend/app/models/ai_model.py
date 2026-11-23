import uuid

from sqlalchemy import Boolean, Integer, String, Text, DECIMAL, TIMESTAMP, Index
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class AIModel(Base):
    __tablename__ = "ai_models"
    __table_args__ = (
        Index(
            "idx_ai_models_active_provider",
            "provider", "sort_order",
            postgresql_where="is_active = true",
        ),
        Index(
            "idx_ai_models_active_tier",
            "is_free_tier", "sort_order",
            postgresql_where="is_active = true",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    model_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    provider: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)

    # Pricing ($ per 1M tokens)
    input_price: Mapped[float] = mapped_column(DECIMAL(10, 4), nullable=False, default=0)
    output_price: Mapped[float] = mapped_column(DECIMAL(10, 4), nullable=False, default=0)
    # Prompt-cache pricing ($ per 1M tokens). NULL → derived from input_price
    # using the provider's default multiplier (llm_router._DEFAULT_CACHE_MULTIPLIERS).
    cache_read_price: Mapped[float | None] = mapped_column(DECIMAL(10, 4), nullable=True)
    cache_write_price: Mapped[float | None] = mapped_column(DECIMAL(10, 4), nullable=True)
    # Long prompts cost more on some models (Claude Haiku 5.5 over 100K input
    # tokens, GPT-6 over 272K): above long_context_threshold input tokens, the
    # call is priced at these (cache reads scale with input). NULL → one price.
    long_context_threshold: Mapped[int | None] = mapped_column(Integer, nullable=True)
    long_input_price: Mapped[float | None] = mapped_column(DECIMAL(10, 4), nullable=True)
    long_output_price: Mapped[float | None] = mapped_column(DECIMAL(10, 4), nullable=True)

    # Credits
    credit_cost: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_free_tier: Mapped[bool] = mapped_column(Boolean, default=False)
    # The least plan that may pick it: NULL → Free if is_free_tier, else Pro.
    # "business" for the premium models (Claude Fable 5.2).
    min_tier: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Capabilities
    context_window: Mapped[int] = mapped_column(Integer, default=200000)
    max_output_tokens: Mapped[int] = mapped_column(Integer, default=4096)
    supports_tools: Mapped[bool] = mapped_column(Boolean, default=True)
    supports_vision: Mapped[bool] = mapped_column(Boolean, default=True)
    supports_streaming: Mapped[bool] = mapped_column(Boolean, default=True)

    # UI metadata
    icon: Mapped[str] = mapped_column(String(50), default="i-lucide-brain")
    color: Mapped[str] = mapped_column(String(20), default="#60a5fa")

    # Admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Set true for rows inserted by the weekly catalog poll — admin must
    # set pricing + activate before the model becomes user-selectable.
    needs_pricing: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
