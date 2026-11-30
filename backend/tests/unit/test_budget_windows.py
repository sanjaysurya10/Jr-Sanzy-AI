from datetime import UTC, datetime

from app.llm.budget import day_start_utc, month_start_utc

DUBLIN = "Europe/Dublin"


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def test_in_winter_dublin_midnight_is_utc_midnight() -> None:
    assert day_start_utc(utc(2026, 12, 1, 15, 0), DUBLIN) == utc(2026, 12, 1, 0, 0)


def test_in_summer_dublin_midnight_is_an_hour_earlier_in_utc() -> None:
    assert day_start_utc(utc(2026, 7, 1, 15, 0), DUBLIN) == utc(2026, 6, 30, 23, 0)


def test_just_after_local_midnight_belongs_to_the_new_local_day() -> None:
    # 23:30 UTC on 1 July is 00:30 on 2 July in Dublin.
    assert day_start_utc(utc(2026, 7, 1, 23, 30), DUBLIN) == utc(2026, 7, 1, 23, 0)


def test_just_before_local_midnight_belongs_to_the_old_local_day() -> None:
    assert day_start_utc(utc(2026, 7, 1, 22, 59), DUBLIN) == utc(2026, 6, 30, 23, 0)


def test_the_day_a_clock_change_happens_still_starts_at_local_midnight() -> None:
    # Clocks go forward in Ireland on 29 March 2026: midnight that day is still UTC+0.
    assert day_start_utc(utc(2026, 3, 29, 12, 0), DUBLIN) == utc(2026, 3, 29, 0, 0)


def test_month_starts_at_local_midnight_on_the_first() -> None:
    assert month_start_utc(utc(2026, 7, 15, 12, 0), DUBLIN) == utc(2026, 6, 30, 23, 0)
    assert month_start_utc(utc(2026, 12, 15, 12, 0), DUBLIN) == utc(2026, 12, 1, 0, 0)


def test_the_last_utc_hour_of_a_month_can_already_be_the_next_local_month() -> None:
    # 23:30 UTC on 30 June is 00:30 on 1 July in Dublin.
    assert month_start_utc(utc(2026, 6, 30, 23, 30), DUBLIN) == utc(2026, 6, 30, 23, 0)


def test_other_timezones_use_their_own_midnight() -> None:
    assert day_start_utc(utc(2026, 12, 1, 3, 0), "America/New_York") == utc(2026, 11, 30, 5, 0)
