import uuid

from sqlalchemy import DECIMAL, Index, Integer, String, Text, TIMESTAMP
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class AgentTemplate(Base):
    __tablename__ = "agent_templates"
    __table_args__ = (
        Index("ix_agent_templates_category_name", "category", "name"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    model_preference: Mapped[str] = mapped_column(String(50), default="auto")
    tools: Mapped[list] = mapped_column(JSONB, default=list)
    max_steps: Mapped[int] = mapped_column(Integer, default=10)
    max_budget: Mapped[float] = mapped_column(DECIMAL(10, 4), default=0.50)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    icon: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
