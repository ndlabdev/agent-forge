from sqlalchemy import String, Integer, ForeignKey, TIMESTAMP, Index, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import uuid

from app.core.database import Base


class CreditTransaction(Base):
    __tablename__ = "credit_transactions"
    __table_args__ = (
        Index("idx_credit_transactions_user_created", "user_id", "created_at"),
        Index("idx_credit_transactions_org", "org_id"),
        Index("idx_credit_transactions_org_created", "org_id", "created_at"),
        Index("idx_credit_transactions_reference", "reference_id", unique=True, postgresql_where="reference_id IS NOT NULL"),
        Index("idx_credit_transactions_user_type_created", "user_id", "type", "created_at"),
        Index("idx_credit_transactions_run", "run_id", postgresql_where=text("run_id IS NOT NULL")),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    org_id: Mapped[str | None] = mapped_column(String, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    reference_id: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
