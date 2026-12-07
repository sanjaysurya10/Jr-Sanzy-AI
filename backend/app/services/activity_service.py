import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from app.models.activity_log import ActivityLog

ACTOR_USER = "user"
ACTOR_SYSTEM = "system"


def record(
    db: Session,
    *,
    user_id: uuid.UUID,
    actor: str,
    action: str,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
) -> ActivityLog:
    """Append one entry. `details` must never hold secrets or email content (FR-ACT-1)."""
    entry = ActivityLog(
        user_id=user_id,
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
    )
    db.add(entry)
    db.flush()
    return entry


def list_latest(db: Session, *, user_id: uuid.UUID, limit: int) -> list[ActivityLog]:
    statement = (
        select(ActivityLog)
        .where(ActivityLog.user_id == user_id)
        .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
        .limit(limit)
    )
    return list(db.scalars(statement))


def search(
    db: Session,
    *,
    user_id: uuid.UUID,
    actor: str | None = None,
    action: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    query: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[ActivityLog], int]:
    """FR-ACT-3. (one page, how many match)."""
    filters = [ActivityLog.user_id == user_id]
    if actor:
        filters.append(ActivityLog.actor == actor)
    if action:
        filters.append(ActivityLog.action.startswith(action, autoescape=True))
    if since:
        filters.append(ActivityLog.created_at >= since)
    if until:
        filters.append(ActivityLog.created_at < until)
    if query:
        filters.append(
            or_(
                ActivityLog.action.icontains(query, autoescape=True),
                cast(ActivityLog.details, String).icontains(query, autoescape=True),
            )
        )
    total = db.scalar(select(func.count(ActivityLog.id)).where(*filters)) or 0
    statement = (
        select(ActivityLog)
        .where(*filters)
        .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(statement)), total
