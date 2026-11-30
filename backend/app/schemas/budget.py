from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Matches the Numeric(10, 4) columns, in euros.
Money = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=4)]


class BudgetUpdate(BaseModel):
    """Send the limit or limits to change; a missing one stays as it is."""

    model_config = ConfigDict(extra="forbid")

    daily_limit_eur: Money | None = None
    monthly_limit_eur: Money | None = None

    @model_validator(mode="after")
    def require_at_least_one_limit(self) -> Self:
        if self.daily_limit_eur is None and self.monthly_limit_eur is None:
            raise ValueError("send daily_limit_eur, monthly_limit_eur or both")
        return self


class BudgetRead(BaseModel):
    daily_limit_eur: float
    monthly_limit_eur: float
