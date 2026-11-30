from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Index, Integer, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UserOwnedMixin, UUIDPrimaryKeyMixin

USAGE_STATUSES = ("ok", "error", "blocked")


class LlmUsage(UUIDPrimaryKeyMixin, TimestampMixin, UserOwnedMixin, Base):
    """One row per model call attempt, including failed and blocked ones (FR-LLM-7).

    Prompt text, replies and images are never stored.
    """

    __tablename__ = "llm_usage"
    __table_args__ = (CheckConstraint("status IN ('ok', 'error', 'blocked')", name="status_valid"),)

    task: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_eur: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    actual_cost_eur: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(Text)
    sensitive: Mapped[bool] = mapped_column(Boolean)
    attempt: Mapped[int] = mapped_column(Integer, default=1)


Index("ix_llm_usage_user_id_created_at", LlmUsage.user_id, LlmUsage.created_at.desc())
