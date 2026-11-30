from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.schemas.budget import BudgetRead, BudgetUpdate
from app.services import usage_service

router = APIRouter(prefix="/settings", tags=["settings"])


@router.patch("/budget", response_model=BudgetRead)
def update_budget(db: DbSession, user: CurrentUser, data: BudgetUpdate) -> BudgetRead:
    """The only way to change the AI spending limits (FR-BUDGET-4). It needs a user JWT; API
    keys, jobs and the AI itself cannot reach it."""
    limits = usage_service.update_budget(
        db, user_id=user.id, daily=data.daily_limit_eur, monthly=data.monthly_limit_eur
    )
    db.commit()
    return BudgetRead(daily_limit_eur=float(limits.daily), monthly_limit_eur=float(limits.monthly))
