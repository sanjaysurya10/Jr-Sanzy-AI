"""Deciding whether the user is really up (PRD 4.8)."""

import uuid
from datetime import datetime, time, timedelta
from statistics import median_low

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import to_user_local, utc_now
from app.models.user import User
from app.models.user_settings import UserSettings
from app.models.wake_event import WakeEvent
from app.schemas.wake import SignalType, WakeSignal, WakeStatus
from app.services import email_sync_service

SECOND_SIGNAL_GAP = timedelta(minutes=30)
# A Shortcut may send a little late, but not a time from another day.
MAX_PAST = timedelta(hours=12)
MAX_FUTURE = timedelta(minutes=5)


def decide(
    *,
    signal: SignalType,
    at: datetime,
    local_time: time,
    earliest: time,
    min_sleep: timedelta,
    confirmed_today: bool,
    first_tentative: datetime | None,
    last_sleep: datetime | None,
) -> tuple[WakeStatus, str]:
    """The rules of FR-WAKE-4 to 6, with no database."""
    if signal == SignalType.SLEEP_FOCUS_ON:
        return WakeStatus.SLEEP, "Going to sleep"
    if signal == SignalType.MANUAL:
        return WakeStatus.CONFIRMED, "You said you are up"
    if confirmed_today:
        return WakeStatus.IGNORED, "Already awake today"
    is_early = local_time < earliest
    if first_tentative is not None:
        if not is_early:
            return WakeStatus.CONFIRMED, "Second signal after your earliest wake time"
        if at - first_tentative >= SECOND_SIGNAL_GAP:
            return WakeStatus.CONFIRMED, "Second signal 30 minutes later"
    if is_early:
        return WakeStatus.TENTATIVE, "Before your earliest wake time"
    if last_sleep is not None and at - last_sleep < min_sleep:
        return WakeStatus.TENTATIVE, "Too little sleep so far"
    return WakeStatus.CONFIRMED, "Awake"


def _settings(db: Session, user_id: uuid.UUID) -> UserSettings:
    return db.scalars(select(UserSettings).where(UserSettings.user_id == user_id)).one()


def record_signal(
    db: Session, *, user: User, data: WakeSignal, now: datetime | None = None
) -> WakeEvent:
    now = now or utc_now()
    at = data.occurred_at or now
    if not now - MAX_PAST <= at <= now + MAX_FUTURE:
        at = now
    local = to_user_local(at, user.timezone)
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(str(user.id)))))
    settings = _settings(db, user.id)
    today = list(
        db.scalars(
            select(WakeEvent)
            .where(WakeEvent.user_id == user.id, WakeEvent.local_date == local.date())
            .order_by(WakeEvent.occurred_at)
        )
    )
    last_sleep = db.scalar(
        select(func.max(WakeEvent.occurred_at)).where(
            WakeEvent.user_id == user.id,
            WakeEvent.status == WakeStatus.SLEEP,
            WakeEvent.occurred_at <= at,
        )
    )
    status, reason = decide(
        signal=data.signal_type,
        at=at,
        local_time=local.time(),
        earliest=settings.earliest_wake_time,
        min_sleep=timedelta(hours=float(settings.min_sleep_hours)),
        confirmed_today=any(event.status == WakeStatus.CONFIRMED for event in today),
        first_tentative=next(
            (event.occurred_at for event in today if event.status == WakeStatus.TENTATIVE), None
        ),
        last_sleep=last_sleep,
    )
    event = WakeEvent(
        user_id=user.id,
        signal_type=data.signal_type,
        occurred_at=at,
        local_date=local.date(),
        status=status,
        reason=reason,
    )
    db.add(event)
    db.flush()
    return event


def claim_greeting(db: Session, *, user: User, event: WakeEvent, now: datetime) -> bool:
    """True once a day, outside quiet hours, when the laptop greeting is on (FR-DESK-3)."""
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(str(user.id)))))
    if not _settings(db, user.id).laptop_greeting_enabled:
        return False
    if email_sync_service.is_quiet(db, user=user, now=now):
        return False
    spoken = db.scalar(
        select(func.count(WakeEvent.id)).where(
            WakeEvent.user_id == user.id,
            WakeEvent.local_date == to_user_local(now, user.timezone).date(),
            WakeEvent.greeting_spoken,
        )
    )
    if spoken:
        return False
    event.greeting_spoken = True
    db.flush()
    return True


def recent_events(db: Session, *, user_id: uuid.UUID, limit: int = 30) -> list[WakeEvent]:
    statement = (
        select(WakeEvent)
        .where(WakeEvent.user_id == user_id)
        .order_by(WakeEvent.occurred_at.desc())
        .limit(limit)
    )
    return list(db.scalars(statement))


def typical_wake_time(db: Session, *, user: User) -> str | None:
    """Median of the last 14 confirmed wakes (FR-WAKE-8)."""
    times = db.scalars(
        select(WakeEvent.occurred_at)
        .where(WakeEvent.user_id == user.id, WakeEvent.status == WakeStatus.CONFIRMED)
        .order_by(WakeEvent.occurred_at.desc())
        .limit(14)
    )
    minutes = [
        local.hour * 60 + local.minute
        for local in (to_user_local(value, user.timezone) for value in times)
    ]
    if not minutes:
        return None
    hour, minute = divmod(median_low(minutes), 60)
    return f"{hour:02d}:{minute:02d}"
