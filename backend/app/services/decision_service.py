"""Proposed changes wait here for the user (PRD 4.10). Nothing runs without approval."""

import uuid
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.time import utc_now
from app.models.decision import Decision, DecisionStatus
from app.models.email_item import EmailItem
from app.models.task import TaskSource
from app.schemas.decisions import DecisionRead, TaskProposal
from app.schemas.tasks import TaskCreate
from app.services import activity_service, task_service

ENTITY_TYPE = "decision"
ADD_TASK_FROM_EMAIL = "add_task_from_email"
SOURCE_EMAIL_TRIAGE = "email_triage"
LIFETIME = timedelta(days=7)

Executor = Callable[[Session, Decision, TaskProposal], uuid.UUID]


def _add_task_from_email(db: Session, decision: Decision, proposal: TaskProposal) -> uuid.UUID:
    task = task_service.create_task(
        db,
        user_id=decision.user_id,
        data=TaskCreate(**proposal.model_dump()),
        source=TaskSource.EMAIL,
        source_ref=decision.id,
    )
    return task.id


EXECUTORS: dict[str, Executor] = {ADD_TASK_FROM_EMAIL: _add_task_from_email}


def _record(db: Session, decision: Decision, action: str, *, actor: str) -> None:
    # The title comes from an email, so only the type is logged (FR-ACT-1).
    activity_service.record(
        db,
        user_id=decision.user_id,
        actor=actor,
        action=f"decision.{action}",
        entity_type=ENTITY_TYPE,
        entity_id=decision.id,
        details={"type": decision.type},
    )


def create_decision(
    db: Session,
    *,
    user_id: uuid.UUID,
    title: str,
    rationale: str,
    proposal: TaskProposal,
) -> Decision:
    decision = Decision(
        user_id=user_id,
        type=ADD_TASK_FROM_EMAIL,
        title=title,
        rationale=rationale,
        payload=proposal.model_dump(mode="json"),
        source=SOURCE_EMAIL_TRIAGE,
        status=DecisionStatus.PENDING,
        expires_at=utc_now() + LIFETIME,
    )
    db.add(decision)
    db.flush()
    _record(db, decision, "created", actor=activity_service.ACTOR_SYSTEM)
    return decision


def to_read(decision: Decision) -> DecisionRead:
    return DecisionRead.model_validate(decision, from_attributes=True)


def list_decisions(
    db: Session, *, user_id: uuid.UUID, status: DecisionStatus | None = None, limit: int = 100
) -> list[Decision]:
    statement = select(Decision).where(Decision.user_id == user_id)
    if status is not None:
        statement = statement.where(Decision.status == status)
    if status == DecisionStatus.PENDING:
        statement = statement.where(Decision.expires_at > utc_now())
    return list(db.scalars(statement.order_by(Decision.created_at.desc()).limit(limit)))


def pending_count(db: Session, *, user_id: uuid.UUID) -> int:
    statement = select(func.count(Decision.id)).where(
        Decision.user_id == user_id,
        Decision.status == DecisionStatus.PENDING,
        Decision.expires_at > utc_now(),
    )
    return db.scalar(statement) or 0


def _lock(db: Session, *, user_id: uuid.UUID, decision_id: uuid.UUID) -> Decision:
    decision = db.scalars(
        select(Decision)
        .where(Decision.id == decision_id, Decision.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if decision is None:
        raise AppError("DECISION_NOT_FOUND", "Decision not found", status_code=404)
    return decision


def _require_open(decision: Decision, now: datetime) -> None:
    if decision.status != DecisionStatus.PENDING or decision.expires_at <= now:
        raise AppError("DECISION_CLOSED", "This decision is no longer open", status_code=409)


def _label_email(db: Session, decision: Decision, label: str) -> None:
    db.execute(
        update(EmailItem)
        .where(EmailItem.decision_id == decision.id, EmailItem.user_id == decision.user_id)
        .values(user_label=label)
    )


def approve(
    db: Session,
    *,
    user_id: uuid.UUID,
    decision_id: uuid.UUID,
    edited: TaskProposal | None = None,
) -> Decision:
    """Run the change and mark the decision in one transaction. Twice is a no-op."""
    now = utc_now()
    decision = _lock(db, user_id=user_id, decision_id=decision_id)
    if decision.status == DecisionStatus.APPROVED:
        return decision
    _require_open(decision, now)
    proposal = edited or TaskProposal.model_validate(decision.payload)
    decision.result_ref = EXECUTORS[decision.type](db, decision, proposal)
    decision.payload = proposal.model_dump(mode="json")
    decision.status = DecisionStatus.APPROVED
    decision.decided_at = now
    _label_email(db, decision, "approved")
    _record(db, decision, "approved", actor=activity_service.ACTOR_USER)
    db.flush()
    return decision


def reject(
    db: Session, *, user_id: uuid.UUID, decision_id: uuid.UUID, reason: str | None = None
) -> Decision:
    now = utc_now()
    decision = _lock(db, user_id=user_id, decision_id=decision_id)
    if decision.status == DecisionStatus.REJECTED:
        return decision
    _require_open(decision, now)
    decision.status = DecisionStatus.REJECTED
    decision.decided_at = now
    decision.reject_reason = reason or None
    _label_email(db, decision, "rejected")
    _record(db, decision, "rejected", actor=activity_service.ACTOR_USER)
    db.flush()
    return decision


def expire_due(db: Session, *, now: datetime) -> int:
    due = list(
        db.scalars(
            select(Decision)
            .where(Decision.status == DecisionStatus.PENDING, Decision.expires_at <= now)
            .with_for_update()
        )
    )
    for decision in due:
        decision.status = DecisionStatus.EXPIRED
        _record(db, decision, "expired", actor="job:decisions-expire")
    db.flush()
    return len(due)
