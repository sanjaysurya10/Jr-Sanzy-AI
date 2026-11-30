from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.core.time import utc_now
from app.schemas.usage import UsageList, UsageSummaryRead
from app.services import usage_service

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("/summary", response_model=UsageSummaryRead)
def get_usage_summary(db: DbSession, user: CurrentUser) -> UsageSummaryRead:
    return usage_service.get_summary(db, user=user, now=utc_now())


@router.get("", response_model=UsageList)
def list_usage(
    db: DbSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: str | None = None,
) -> usage_service.UsagePage:
    return usage_service.list_usage(db, user_id=user.id, limit=limit, cursor=cursor)
