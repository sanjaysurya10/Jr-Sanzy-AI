import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.core.pagination import decode_cursor, encode_cursor
from app.llm import pricing
from app.llm.budget import BudgetController, BudgetLimits, SpendSnapshot, month_start_utc
from app.llm.usage import STATUS_BLOCKED
from app.models.llm_usage import LlmUsage
from app.models.user import User
from app.schemas.usage import CallCount, UsageSnapshot, UsageSummaryRead

_budget = BudgetController()


@dataclass(frozen=True)
class UsagePage:
    items: list[LlmUsage]
    next_cursor: str | None


def _to_snapshot(spend: SpendSnapshot, limits: BudgetLimits) -> UsageSnapshot:
    return UsageSnapshot(
        spent_today_eur=float(spend.spent_today),
        spent_month_eur=float(spend.spent_month),
        daily_limit_eur=float(limits.daily),
        monthly_limit_eur=float(limits.monthly),
        calls_today=spend.calls_today,
        free_tier_only=limits.daily == 0 and limits.monthly == 0,
    )


def get_snapshot(db: Session, *, user: User, now: datetime) -> UsageSnapshot:
    return _to_snapshot(_budget.spend(db, user.id, now), _budget.get_limits(db, user.id))


def _calls_grouped_by(
    db: Session, user: User, column: InstrumentedAttribute[str], since: datetime
) -> list[CallCount]:
    rows = db.execute(
        select(column, func.count())
        .where(
            LlmUsage.user_id == user.id,
            LlmUsage.created_at >= since,
            LlmUsage.status != STATUS_BLOCKED,
        )
        .group_by(column)
        .order_by(func.count().desc(), column)
    ).all()
    return [CallCount(name=str(name), calls=int(calls)) for name, calls in rows]


def get_summary(db: Session, *, user: User, now: datetime) -> UsageSummaryRead:
    spend = _budget.spend(db, user.id, now)
    snapshot = _to_snapshot(spend, _budget.get_limits(db, user.id))
    month_start = month_start_utc(now, user.timezone)
    return UsageSummaryRead(
        **snapshot.model_dump(),
        calls_month=spend.calls_month,
        calls_by_task=_calls_grouped_by(db, user, LlmUsage.task, month_start),
        calls_by_provider=_calls_grouped_by(db, user, LlmUsage.provider, month_start),
        pricing_last_verified=pricing.PRICING_LAST_VERIFIED,
        pricing_is_stale=pricing.is_pricing_stale(now.date()),
    )


def list_usage(db: Session, *, user_id: uuid.UUID, limit: int, cursor: str | None) -> UsagePage:
    offset = decode_cursor(cursor)
    statement = (
        select(LlmUsage)
        .where(LlmUsage.user_id == user_id)
        .order_by(LlmUsage.created_at.desc(), LlmUsage.id.desc())
        .offset(offset)
        .limit(limit + 1)
    )
    rows = list(db.scalars(statement))
    has_more = len(rows) > limit
    return UsagePage(
        items=rows[:limit], next_cursor=encode_cursor(offset + limit) if has_more else None
    )


def update_budget(
    db: Session, *, user_id: uuid.UUID, daily: Decimal | None, monthly: Decimal | None
) -> BudgetLimits:
    return _budget.update_limits(db, user_id, daily=daily, monthly=monthly)
