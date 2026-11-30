from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.llm.budget import BudgetController
from app.models.activity_log import ActivityLog
from app.models.budget_change import BudgetChange
from app.models.llm_usage import LlmUsage
from app.models.user import User
from app.services import user_service

budget = BudgetController()
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)  # winter: Dublin is UTC+0


def add_usage(
    db: Session,
    user: User,
    *,
    status: str = "ok",
    estimated: str = "0",
    actual: str | None = None,
    created_at: datetime = NOW,
) -> None:
    db.add(
        LlmUsage(
            user_id=user.id,
            task="briefing",
            provider="fake",
            model="fake-model",
            status=status,
            sensitive=False,
            attempt=1,
            estimated_cost_eur=Decimal(estimated),
            actual_cost_eur=None if actual is None else Decimal(actual),
            created_at=created_at,
        )
    )
    db.flush()


def set_limits(db: Session, user: User, daily: str, monthly: str) -> None:
    budget.update_limits(db, user.id, daily=Decimal(daily), monthly=Decimal(monthly))


def count(db: Session, model: type[object]) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


# --- Defaults and free tier -------------------------------------------------------------


def test_new_users_start_with_both_limits_at_zero(db_session: Session, user: User) -> None:
    limits = budget.get_limits(db_session, user.id)

    assert (limits.daily, limits.monthly) == (Decimal(0), Decimal(0))


def test_a_free_call_is_allowed_even_with_zero_limits(db_session: Session, user: User) -> None:
    assert budget.allows(db_session, user.id, Decimal(0), NOW) is True


def test_a_paid_call_is_blocked_with_zero_limits(db_session: Session, user: User) -> None:
    assert budget.allows(db_session, user.id, Decimal("0.000001"), NOW) is False


# --- Daily and monthly limits -----------------------------------------------------------


def test_spending_exactly_up_to_the_daily_limit_is_allowed(db_session: Session, user: User) -> None:
    set_limits(db_session, user, daily="1.00", monthly="10.00")
    add_usage(db_session, user, actual="0.40")

    assert budget.allows(db_session, user.id, Decimal("0.60"), NOW) is True
    assert budget.allows(db_session, user.id, Decimal("0.600001"), NOW) is False


def test_the_monthly_limit_blocks_even_when_the_daily_limit_has_room(
    db_session: Session, user: User
) -> None:
    set_limits(db_session, user, daily="5.00", monthly="5.00")
    add_usage(db_session, user, actual="3.00", created_at=datetime(2026, 12, 3, 9, 0, tzinfo=UTC))

    assert budget.allows(db_session, user.id, Decimal("2.00"), NOW) is True
    assert budget.allows(db_session, user.id, Decimal("2.01"), NOW) is False


def test_yesterdays_spend_does_not_count_towards_todays_limit(
    db_session: Session, user: User
) -> None:
    set_limits(db_session, user, daily="1.00", monthly="10.00")
    add_usage(db_session, user, actual="1.00", created_at=datetime(2026, 12, 14, 12, 0, tzinfo=UTC))

    assert budget.allows(db_session, user.id, Decimal("1.00"), NOW) is True


def test_last_months_spend_does_not_count_towards_this_months_limit(
    db_session: Session, user: User
) -> None:
    set_limits(db_session, user, daily="1.00", monthly="1.00")
    add_usage(db_session, user, actual="1.00", created_at=datetime(2026, 11, 30, 12, 0, tzinfo=UTC))

    assert budget.allows(db_session, user.id, Decimal("1.00"), NOW) is True


def test_other_users_spend_is_ignored(db_session: Session, user: User) -> None:
    other = user_service.get_or_create_user(db_session, auth_user_id="someone-else", email=None)
    set_limits(db_session, user, daily="1.00", monthly="1.00")
    add_usage(db_session, other, actual="5.00")

    assert budget.allows(db_session, user.id, Decimal("1.00"), NOW) is True


# --- What counts as spend ---------------------------------------------------------------


def test_actual_cost_is_used_when_known_and_the_estimate_otherwise(
    db_session: Session, user: User
) -> None:
    add_usage(db_session, user, estimated="0.50", actual="0.10")  # finished: actual wins
    add_usage(db_session, user, status="error", estimated="0.30", actual=None)  # failed: estimate

    snapshot = budget.spend(db_session, user.id, NOW)

    assert snapshot.spent_today == Decimal("0.40")


def test_blocked_attempts_never_ran_so_they_are_not_spend(db_session: Session, user: User) -> None:
    add_usage(db_session, user, status="blocked", estimated="9.00")

    snapshot = budget.spend(db_session, user.id, NOW)

    assert (snapshot.spent_today, snapshot.calls_today) == (Decimal(0), 0)


def test_free_calls_cost_nothing_but_still_count_as_calls(db_session: Session, user: User) -> None:
    add_usage(db_session, user, estimated="0", actual="0")
    add_usage(db_session, user, estimated="0", actual="0")

    snapshot = budget.spend(db_session, user.id, NOW)

    assert (snapshot.spent_today, snapshot.calls_today, snapshot.calls_month) == (Decimal(0), 2, 2)


def test_call_counters_split_today_from_the_month(db_session: Session, user: User) -> None:
    add_usage(db_session, user, created_at=NOW)
    add_usage(db_session, user, created_at=datetime(2026, 12, 2, 9, 0, tzinfo=UTC))

    snapshot = budget.spend(db_session, user.id, NOW)

    assert (snapshot.calls_today, snapshot.calls_month) == (1, 2)


# --- The user's own day and month -------------------------------------------------------


def test_the_day_boundary_follows_the_users_timezone_not_utc(
    db_session: Session, user: User
) -> None:
    summer_now = datetime(2026, 7, 1, 23, 30, tzinfo=UTC)  # 00:30 on 2 July in Dublin
    add_usage(db_session, user, actual="1", created_at=datetime(2026, 7, 1, 22, 30, tzinfo=UTC))
    add_usage(db_session, user, actual="2", created_at=datetime(2026, 7, 1, 23, 10, tzinfo=UTC))

    snapshot = budget.spend(db_session, user.id, summer_now)

    assert snapshot.spent_today == Decimal(2)  # only the row from after local midnight
    assert snapshot.spent_month == Decimal(3)


def test_the_month_boundary_follows_the_users_timezone(db_session: Session, user: User) -> None:
    now = datetime(2026, 7, 15, 12, 0, tzinfo=UTC)
    # 23:30 UTC on 30 June is already 1 July in Dublin.
    add_usage(db_session, user, actual="1", created_at=datetime(2026, 6, 30, 23, 30, tzinfo=UTC))
    add_usage(db_session, user, actual="4", created_at=datetime(2026, 6, 30, 22, 30, tzinfo=UTC))

    assert budget.spend(db_session, user.id, now).spent_month == Decimal(1)


def test_another_timezone_gets_its_own_day(db_session: Session, user: User) -> None:
    user.timezone = "America/New_York"
    db_session.flush()
    now = datetime(2026, 12, 1, 3, 0, tzinfo=UTC)  # still 30 November evening in New York
    add_usage(db_session, user, actual="1", created_at=datetime(2026, 11, 30, 20, 0, tzinfo=UTC))

    assert budget.spend(db_session, user.id, now).spent_today == Decimal(1)


# --- Changing the limits ----------------------------------------------------------------


def test_changing_limits_saves_them_and_writes_an_audit_row_and_an_activity_entry(
    db_session: Session, user: User
) -> None:
    result = budget.update_limits(db_session, user.id, daily=Decimal("2.5"), monthly=Decimal("20"))

    assert (result.daily, result.monthly) == (Decimal("2.5"), Decimal(20))
    assert budget.get_limits(db_session, user.id) == result
    change = db_session.scalars(select(BudgetChange)).one()
    assert (change.old_daily, change.new_daily) == (Decimal(0), Decimal("2.5"))
    assert (change.old_monthly, change.new_monthly) == (Decimal(0), Decimal(20))
    entry = db_session.scalars(
        select(ActivityLog).where(ActivityLog.action == "budget.changed")
    ).one()
    assert entry.actor == "user"
    assert entry.details == {
        "old_daily": "0.0000",
        "new_daily": "2.5",
        "old_monthly": "0.0000",
        "new_monthly": "20",
    }


def test_a_partial_change_keeps_the_other_limit(db_session: Session, user: User) -> None:
    set_limits(db_session, user, daily="1", monthly="10")

    result = budget.update_limits(db_session, user.id, daily=None, monthly=Decimal("30"))

    assert (result.daily, result.monthly) == (Decimal(1), Decimal(30))


def test_setting_the_same_values_again_records_nothing(db_session: Session, user: User) -> None:
    set_limits(db_session, user, daily="1", monthly="10")
    changes_before = count(db_session, BudgetChange)

    budget.update_limits(db_session, user.id, daily=Decimal("1"), monthly=Decimal("10"))

    assert count(db_session, BudgetChange) == changes_before


def test_a_daily_limit_above_the_monthly_limit_is_refused(db_session: Session, user: User) -> None:
    set_limits(db_session, user, daily="1", monthly="10")

    with pytest.raises(AppError) as error:
        budget.update_limits(db_session, user.id, daily=Decimal("11"), monthly=None)

    assert error.value.status_code == 422
    assert error.value.code == "VALIDATION_ERROR"
    assert budget.get_limits(db_session, user.id).daily == Decimal(1)


def test_a_refused_change_leaves_no_audit_trail(db_session: Session, user: User) -> None:
    with pytest.raises(AppError):
        budget.update_limits(db_session, user.id, daily=Decimal("5"), monthly=Decimal("1"))

    assert count(db_session, BudgetChange) == 0


# --- Blocked-call logging and the once-a-day push ---------------------------------------


def test_every_block_is_logged_but_only_the_first_of_the_day_asks_for_a_push(
    db_session: Session, user: User
) -> None:
    first = budget.record_block(db_session, user.id, task="briefing")
    second = budget.record_block(db_session, user.id, task="food_estimate")

    assert (first, second) == (True, False)
    blocked = db_session.scalars(
        select(ActivityLog).where(ActivityLog.action == "budget.blocked")
    ).all()
    assert len(blocked) == 2
    assert {entry.actor for entry in blocked} == {"llm_router"}
    assert count(db_session, ActivityLog) - len(blocked) == 1  # the single notified marker


def test_the_next_local_day_may_send_another_push(db_session: Session, user: User) -> None:
    day_one = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    day_two = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    budget.record_block(db_session, user.id, task="briefing", now=day_one)
    marker = db_session.scalars(
        select(ActivityLog).where(ActivityLog.action == "budget.blocked_notified")
    ).one()
    marker.created_at = day_one
    db_session.flush()

    assert budget.record_block(db_session, user.id, task="briefing", now=day_two) is True
