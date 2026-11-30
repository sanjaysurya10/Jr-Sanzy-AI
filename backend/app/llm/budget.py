"""The budget controller: checks cost before every model call (FR-BUDGET-1..5).

Spend is the sum of what calls cost (the provider's reported cost, or the estimate when the
call failed before reporting one) in the user's own local day and month. Blocked attempts never
ran, so they never count as spend. Free-tier calls estimate zero and therefore always pass, even
with both limits at their default of zero.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, ErrorCode
from app.core.time import utc_now
from app.llm.usage import STATUS_BLOCKED
from app.models.activity_log import ActivityLog
from app.models.budget_change import BudgetChange
from app.models.llm_usage import LlmUsage
from app.models.user import User
from app.models.user_settings import UserSettings
from app.services import activity_service

ACTION_BLOCKED = "budget.blocked"
ACTION_BLOCKED_NOTIFIED = "budget.blocked_notified"
ACTION_CHANGED = "budget.changed"
ACTOR_ROUTER = "llm_router"
ZERO = Decimal(0)


@dataclass(frozen=True)
class BudgetLimits:
    daily: Decimal
    monthly: Decimal


@dataclass(frozen=True)
class SpendSnapshot:
    spent_today: Decimal
    spent_month: Decimal
    calls_today: int
    calls_month: int


def _local_midnight_utc(local_date_value: datetime, zone: ZoneInfo) -> datetime:
    return datetime.combine(local_date_value.date(), time.min, tzinfo=zone).astimezone(UTC)


def day_start_utc(now: datetime, timezone: str) -> datetime:
    zone = ZoneInfo(timezone)
    return _local_midnight_utc(now.astimezone(zone), zone)


def month_start_utc(now: datetime, timezone: str) -> datetime:
    zone = ZoneInfo(timezone)
    return _local_midnight_utc(now.astimezone(zone).replace(day=1), zone)


class BudgetController:
    def _user(self, db: Session, user_id: uuid.UUID) -> User:
        return db.scalars(select(User).where(User.id == user_id)).one()

    def _settings(self, db: Session, user_id: uuid.UUID) -> UserSettings:
        return db.scalars(select(UserSettings).where(UserSettings.user_id == user_id)).one()

    def get_limits(self, db: Session, user_id: uuid.UUID) -> BudgetLimits:
        settings = self._settings(db, user_id)
        return BudgetLimits(daily=settings.daily_limit_eur, monthly=settings.monthly_limit_eur)

    def _spent_since(self, db: Session, user_id: uuid.UUID, since: datetime) -> tuple[Decimal, int]:
        spent, calls = db.execute(
            select(
                func.coalesce(
                    func.sum(func.coalesce(LlmUsage.actual_cost_eur, LlmUsage.estimated_cost_eur)),
                    ZERO,
                ),
                func.count(),
            ).where(
                LlmUsage.user_id == user_id,
                LlmUsage.created_at >= since,
                LlmUsage.status != STATUS_BLOCKED,
            )
        ).one()
        return Decimal(spent), int(calls)

    def spend(self, db: Session, user_id: uuid.UUID, now: datetime | None = None) -> SpendSnapshot:
        moment = now or utc_now()
        timezone = self._user(db, user_id).timezone
        spent_today, calls_today = self._spent_since(db, user_id, day_start_utc(moment, timezone))
        spent_month, calls_month = self._spent_since(db, user_id, month_start_utc(moment, timezone))
        return SpendSnapshot(spent_today, spent_month, calls_today, calls_month)

    def allows(
        self,
        db: Session,
        user_id: uuid.UUID,
        estimated_cost: Decimal,
        now: datetime | None = None,
    ) -> bool:
        """True only if today's and this month's spend plus the estimate stay within both limits."""
        limits = self.get_limits(db, user_id)
        snapshot = self.spend(db, user_id, now)
        return (
            snapshot.spent_today + estimated_cost <= limits.daily
            and snapshot.spent_month + estimated_cost <= limits.monthly
        )

    def update_limits(
        self,
        db: Session,
        user_id: uuid.UUID,
        *,
        daily: Decimal | None,
        monthly: Decimal | None,
    ) -> BudgetLimits:
        """Change the limits (FR-BUDGET-4). Only the PATCH endpoint, with a user JWT, calls this."""
        settings = self._settings(db, user_id)
        old = BudgetLimits(settings.daily_limit_eur, settings.monthly_limit_eur)
        new = BudgetLimits(
            daily=old.daily if daily is None else daily,
            monthly=old.monthly if monthly is None else monthly,
        )
        if new.daily > new.monthly:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "The daily limit cannot be higher than the monthly limit",
                details={"daily_limit_eur": str(new.daily), "monthly_limit_eur": str(new.monthly)},
            )
        if new == old:
            return old

        settings.daily_limit_eur = new.daily
        settings.monthly_limit_eur = new.monthly
        db.add(
            BudgetChange(
                user_id=user_id,
                old_daily=old.daily,
                new_daily=new.daily,
                old_monthly=old.monthly,
                new_monthly=new.monthly,
            )
        )
        activity_service.record(
            db,
            user_id=user_id,
            actor=activity_service.ACTOR_USER,
            action=ACTION_CHANGED,
            entity_type="budget",
            details={
                "old_daily": str(old.daily),
                "new_daily": str(new.daily),
                "old_monthly": str(old.monthly),
                "new_monthly": str(new.monthly),
            },
        )
        db.flush()
        return new

    def record_block(
        self, db: Session, user_id: uuid.UUID, *, task: str, now: datetime | None = None
    ) -> bool:
        """Log a blocked call. Returns True for the first block of the user's day, which is the
        only one that sends a push notification (FR-BUDGET-5)."""
        moment = now or utc_now()
        activity_service.record(
            db,
            user_id=user_id,
            actor=ACTOR_ROUTER,
            action=ACTION_BLOCKED,
            entity_type="llm_call",
            details={"task": task},
        )
        since = day_start_utc(moment, self._user(db, user_id).timezone)
        already_notified = db.scalar(
            select(func.count())
            .select_from(ActivityLog)
            .where(
                ActivityLog.user_id == user_id,
                ActivityLog.action == ACTION_BLOCKED_NOTIFIED,
                ActivityLog.created_at >= since,
            )
        )
        if already_notified:
            return False
        activity_service.record(
            db,
            user_id=user_id,
            actor=ACTOR_ROUTER,
            action=ACTION_BLOCKED_NOTIFIED,
            entity_type="llm_call",
            details={"task": task},
        )
        return True
