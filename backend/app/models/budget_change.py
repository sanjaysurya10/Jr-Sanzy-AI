from decimal import Decimal

from sqlalchemy import Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UserOwnedMixin, UUIDPrimaryKeyMixin


class BudgetChange(UUIDPrimaryKeyMixin, TimestampMixin, UserOwnedMixin, Base):
    """Audit of every change to the AI spending limits (FR-BUDGET-4)."""

    __tablename__ = "budget_changes"

    old_daily: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    new_daily: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    old_monthly: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    new_monthly: Mapped[Decimal] = mapped_column(Numeric(10, 4))
