from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import CurrentUser, DbSession, LlmRouterDep, get_notification_service
from app.schemas.briefing import BriefingList, BriefingRead, BriefingToday
from app.services import briefing_service
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/briefing", tags=["briefing"])


@router.get("/today", response_model=BriefingToday)
def get_today(db: DbSession, user: CurrentUser) -> BriefingToday:
    briefing = briefing_service.current(db, user_id=user.id, day=briefing_service.today_for(user))
    return BriefingToday(briefing=BriefingRead.model_validate(briefing) if briefing else None)


@router.post("/generate", response_model=BriefingRead)
async def generate(
    db: DbSession,
    user: CurrentUser,
    llm: LlmRouterDep,
    notifier: Annotated[NotificationService, Depends(get_notification_service)],
) -> BriefingRead:
    briefing = await briefing_service.generate(
        db, llm, notifier, user=user, trigger="manual", replace=True
    )
    return BriefingRead.model_validate(briefing)


@router.get("/history", response_model=BriefingList)
def get_history(db: DbSession, user: CurrentUser) -> BriefingList:
    items = briefing_service.history(db, user_id=user.id)
    return BriefingList(items=[BriefingRead.model_validate(item) for item in items])
