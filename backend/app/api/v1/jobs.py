from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import (
    DbSession,
    Gmail,
    LlmRouterDep,
    TokenCipherDep,
    get_notification_service,
    require_job_secret,
)
from app.schemas.jobs import JobResult
from app.services import job_service
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/jobs", tags=["jobs"], dependencies=[Depends(require_job_secret)])


@router.post("/email-sync", response_model=JobResult)
async def email_sync(
    db: DbSession,
    client: Gmail,
    cipher: TokenCipherDep,
    llm: LlmRouterDep,
    notifier: Annotated[NotificationService, Depends(get_notification_service)],
) -> JobResult:
    run = await job_service.sync_email(db, client, cipher, llm, notifier)
    return JobResult.model_validate(run)


@router.post("/decisions-expire", response_model=JobResult)
def decisions_expire(db: DbSession) -> JobResult:
    return JobResult.model_validate(job_service.expire_decisions(db))


@router.post("/briefing-fallback", response_model=JobResult)
async def briefing_fallback(
    db: DbSession,
    llm: LlmRouterDep,
    notifier: Annotated[NotificationService, Depends(get_notification_service)],
) -> JobResult:
    return JobResult.model_validate(await job_service.briefing_fallback(db, llm, notifier))


@router.post("/retention-cleanup", response_model=JobResult)
def retention_cleanup(db: DbSession) -> JobResult:
    return JobResult.model_validate(job_service.clean_up(db))
