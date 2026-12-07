import uuid

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.models.decision import DecisionStatus
from app.schemas.decisions import DecisionApprove, DecisionList, DecisionRead, DecisionReject
from app.services import decision_service

router = APIRouter(prefix="/decisions", tags=["decisions"])


@router.get("", response_model=DecisionList)
def list_decisions(
    db: DbSession, user: CurrentUser, status: DecisionStatus | None = None
) -> DecisionList:
    decisions = decision_service.list_decisions(db, user_id=user.id, status=status)
    return DecisionList(
        items=[decision_service.to_read(decision) for decision in decisions],
        pending_count=decision_service.pending_count(db, user_id=user.id),
    )


@router.post("/{decision_id}/approve", response_model=DecisionRead)
def approve(
    db: DbSession, user: CurrentUser, decision_id: uuid.UUID, data: DecisionApprove
) -> DecisionRead:
    decision = decision_service.approve(
        db, user_id=user.id, decision_id=decision_id, edited=data.payload
    )
    db.commit()
    return decision_service.to_read(decision)


@router.post("/{decision_id}/reject", response_model=DecisionRead)
def reject(
    db: DbSession, user: CurrentUser, decision_id: uuid.UUID, data: DecisionReject
) -> DecisionRead:
    decision = decision_service.reject(
        db, user_id=user.id, decision_id=decision_id, reason=data.reason
    )
    db.commit()
    return decision_service.to_read(decision)
