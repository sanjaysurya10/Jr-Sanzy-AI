import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class UsageRowRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    task: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    estimated_cost_eur: float
    actual_cost_eur: float | None
    latency_ms: int | None
    status: str
    error_code: str | None
    sensitive: bool
    attempt: int


class UsageList(BaseModel):
    items: list[UsageRowRead]
    next_cursor: str | None


class CallCount(BaseModel):
    name: str
    calls: int


class UsageSnapshot(BaseModel):
    """The small version shown on the dashboard (FR-DASH-1)."""

    spent_today_eur: float
    spent_month_eur: float
    daily_limit_eur: float
    monthly_limit_eur: float
    calls_today: int
    free_tier_only: bool


class UsageSummaryRead(UsageSnapshot):
    """Everything the usage page needs (PRD 6.2)."""

    calls_month: int
    calls_by_task: list[CallCount]
    calls_by_provider: list[CallCount]
    pricing_last_verified: date
    pricing_is_stale: bool
