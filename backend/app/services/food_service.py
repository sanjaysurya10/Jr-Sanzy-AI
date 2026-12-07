"""Food diary (PRD 4.5). The model estimates; the user can correct every number."""

import hashlib
import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import anyio.to_thread
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.time import to_user_local, utc_now
from app.llm.errors import LLMError, to_app_error
from app.llm.router import LLMRouter
from app.llm.types import PromptInput, TaskType
from app.models.food_log import FoodLog, FoodSource
from app.models.idempotency_key import IdempotencyKey
from app.models.user import User
from app.models.user_settings import UserSettings
from app.schemas.food import (
    FoodDaySummary,
    FoodEstimate,
    FoodItem,
    FoodLogCreate,
    FoodLogRead,
    FoodLogUpdate,
    FoodPhotoResult,
    Totals,
)
from app.services import activity_service, image_service

ENTITY_TYPE = "food_log"
ENDPOINT = "food.photo"
DUPLICATE_WINDOW = timedelta(minutes=10)
IDEMPOTENCY_WINDOW = timedelta(hours=24)
NO_FOOD_REPLY = "I couldn't see any food, so nothing was logged."


def _totals(items: list[FoodItem]) -> Totals:
    return Totals(
        calories_kcal=round(sum(item.calories_kcal for item in items), 1),
        protein_g=round(sum(item.protein_g for item in items), 1),
        carbs_g=round(sum(item.carbs_g for item in items), 1),
        fat_g=round(sum(item.fat_g for item in items), 1),
    )


def _set_items(log: FoodLog, items: list[FoodItem]) -> None:
    totals = _totals(items)
    log.items = [item.model_dump() for item in items]
    log.calories_kcal = totals.calories_kcal
    log.protein_g = totals.protein_g
    log.carbs_g = totals.carbs_g
    log.fat_g = totals.fat_g


def to_read(log: FoodLog) -> FoodLogRead:
    return FoodLogRead(
        id=log.id,
        eaten_at=log.eaten_at,
        source=FoodSource(log.source),
        note=log.note,
        items=[FoodItem.model_validate(item) for item in log.items],
        totals=Totals(
            calories_kcal=log.calories_kcal,
            protein_g=log.protein_g,
            carbs_g=log.carbs_g,
            fat_g=log.fat_g,
        ),
    )


def create_log(
    db: Session,
    *,
    user_id: uuid.UUID,
    items: list[FoodItem],
    source: FoodSource,
    eaten_at: datetime | None = None,
    note: str | None = None,
    image_sha256: str | None = None,
) -> FoodLog:
    log = FoodLog(
        user_id=user_id,
        eaten_at=eaten_at or utc_now(),
        source=source.value,
        note=note or None,
        image_sha256=image_sha256,
    )
    _set_items(log, items)
    db.add(log)
    db.flush()
    activity_service.record(
        db,
        user_id=user_id,
        actor=activity_service.ACTOR_USER,
        action="food.logged",
        entity_type=ENTITY_TYPE,
        entity_id=log.id,
        details={"title": ", ".join(item.name for item in items)[:200]},
    )
    return log


def create_manual(db: Session, *, user_id: uuid.UUID, data: FoodLogCreate) -> FoodLog:
    return create_log(
        db,
        user_id=user_id,
        items=data.items,
        source=FoodSource.MANUAL,
        eaten_at=data.eaten_at,
        note=data.note,
    )


def get_log(db: Session, *, user_id: uuid.UUID, log_id: uuid.UUID) -> FoodLog:
    log = db.scalars(
        select(FoodLog).where(FoodLog.id == log_id, FoodLog.user_id == user_id)
    ).first()
    if log is None:
        raise AppError("FOOD_LOG_NOT_FOUND", "Food entry not found", status_code=404)
    return log


def update_log(
    db: Session, *, user_id: uuid.UUID, log_id: uuid.UUID, data: FoodLogUpdate
) -> FoodLog:
    log = get_log(db, user_id=user_id, log_id=log_id)
    if data.items is not None:
        _set_items(log, data.items)
    if data.eaten_at is not None:
        log.eaten_at = data.eaten_at
    if "note" in data.model_fields_set:
        log.note = data.note or None
    db.flush()
    return log


def delete_log(db: Session, *, user_id: uuid.UUID, log_id: uuid.UUID) -> None:
    log = get_log(db, user_id=user_id, log_id=log_id)
    activity_service.record(
        db,
        user_id=user_id,
        actor=activity_service.ACTOR_USER,
        action="food.deleted",
        entity_type=ENTITY_TYPE,
        entity_id=log.id,
        details={},
    )
    db.delete(log)
    db.flush()


def local_today(user: User, *, now: datetime | None = None) -> date:
    return to_user_local(now or utc_now(), user.timezone).date()


def list_logs(db: Session, *, user: User, first: date, last: date) -> list[FoodLog]:
    """Entries between two local days, both included, newest first."""
    zone = ZoneInfo(user.timezone)
    start = datetime.combine(first, time.min, tzinfo=zone)
    end = datetime.combine(last + timedelta(days=1), time.min, tzinfo=zone)
    statement = (
        select(FoodLog)
        .where(FoodLog.user_id == user.id, FoodLog.eaten_at >= start, FoodLog.eaten_at < end)
        .order_by(FoodLog.eaten_at.desc(), FoodLog.id.desc())
    )
    return list(db.scalars(statement))


def day_summary(db: Session, *, user: User, day: date) -> FoodDaySummary:
    logs = list_logs(db, user=user, first=day, last=day)
    settings = db.scalars(select(UserSettings).where(UserSettings.user_id == user.id)).first()
    return FoodDaySummary(
        date=day,
        totals=Totals(
            calories_kcal=round(sum(log.calories_kcal for log in logs), 1),
            protein_g=round(sum(log.protein_g for log in logs), 1),
            carbs_g=round(sum(log.carbs_g for log in logs), 1),
            fat_g=round(sum(log.fat_g for log in logs), 1),
        ),
        calorie_target=settings.calorie_target if settings else None,
        protein_target_g=settings.protein_target_g if settings else None,
    )


def summary_text(db: Session, *, user: User, log: FoodLog) -> str:
    """For example "About 620 kcal, 32 g protein. Today: 1,450 / 2,200 kcal." (FR-FOOD-5)"""
    summary = day_summary(db, user=user, day=local_today(user))
    target = f" / {summary.calorie_target:,}" if summary.calorie_target else ""
    return (
        f"About {log.calories_kcal:,.0f} kcal, {log.protein_g:,.0f} g protein. "
        f"Today: {summary.totals.calories_kcal:,.0f}{target} kcal."
    )


async def estimate(
    llm: LLMRouter, *, user_id: uuid.UUID, context: str, image: bytes | None = None
) -> FoodEstimate:
    result = await llm.generate(
        TaskType.FOOD_ESTIMATE,
        PromptInput("food_estimate", {"context": context or "none"}),
        user_id=user_id,
        sensitive=False,
        response_schema=FoodEstimate,
        images=[image] if image else None,
    )
    assert isinstance(result.parsed, FoodEstimate)  # noqa: S101
    return result.parsed


def _find_repeat(
    db: Session, *, user_id: uuid.UUID, digest: str, idempotency_key: str | None, now: datetime
) -> FoodLog | None:
    """The entry an identical earlier request already made (FR-IDEM-1, FR-IDEM-2)."""
    if idempotency_key is not None:
        record = db.scalars(
            select(IdempotencyKey).where(
                IdempotencyKey.user_id == user_id,
                IdempotencyKey.key == idempotency_key,
                IdempotencyKey.endpoint == ENDPOINT,
                IdempotencyKey.created_at > now - IDEMPOTENCY_WINDOW,
            )
        ).first()
        if record is not None and (earlier := db.get(FoodLog, record.resource_id)):
            return earlier
    return db.scalars(
        select(FoodLog)
        .where(
            FoodLog.user_id == user_id,
            FoodLog.image_sha256 == digest,
            FoodLog.created_at > now - DUPLICATE_WINDOW,
        )
        .order_by(FoodLog.created_at.desc())
    ).first()


def _photo_result(db: Session, *, user: User, log: FoodLog) -> FoodPhotoResult:
    entry = to_read(log)
    return FoodPhotoResult(
        id=entry.id,
        eaten_at=entry.eaten_at,
        items=entry.items,
        totals=entry.totals,
        summary_text=summary_text(db, user=user, log=log),
    )


async def log_photo(
    db: Session,
    llm: LLMRouter,
    *,
    user: User,
    data: bytes,
    note: str | None = None,
    eaten_at: datetime | None = None,
    idempotency_key: str | None = None,
) -> FoodPhotoResult:
    now = utc_now()
    digest = hashlib.sha256(data).hexdigest()
    user_id = user.id

    def find_existing() -> FoodPhotoResult | None:
        log = _find_repeat(
            db, user_id=user_id, digest=digest, idempotency_key=idempotency_key, now=now
        )
        return _photo_result(db, user=user, log=log) if log else None

    existing = await anyio.to_thread.run_sync(find_existing)
    if existing is not None:
        return existing

    image = await anyio.to_thread.run_sync(image_service.to_model_jpeg, data)
    try:
        estimated = await estimate(llm, user_id=user_id, context=note or "", image=image)
    except LLMError as error:
        raise to_app_error(error) from error
    if not estimated.items:
        return FoodPhotoResult(
            id=None, eaten_at=None, items=[], totals=None, summary_text=NO_FOOD_REPLY
        )

    def save() -> FoodPhotoResult:
        # A copy of this request may have finished while the model was working.
        db.execute(select(func.pg_advisory_xact_lock(func.hashtext(str(user_id)))))
        repeat = find_existing()
        if repeat is not None:
            db.commit()
            return repeat
        log = create_log(
            db,
            user_id=user_id,
            items=estimated.items,
            source=FoodSource.PHOTO,
            eaten_at=eaten_at,
            note=note,
            image_sha256=digest,
        )
        if idempotency_key is not None:
            # An expired key, or one whose entry was deleted, may be used again.
            db.execute(
                delete(IdempotencyKey).where(
                    IdempotencyKey.user_id == user_id,
                    IdempotencyKey.key == idempotency_key,
                    IdempotencyKey.endpoint == ENDPOINT,
                )
            )
            db.add(
                IdempotencyKey(
                    user_id=user_id, key=idempotency_key, endpoint=ENDPOINT, resource_id=log.id
                )
            )
        result = _photo_result(db, user=user, log=log)
        db.commit()
        return result

    return await anyio.to_thread.run_sync(save)
