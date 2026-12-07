from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import AwareDatetime

from app.api.deps import CurrentUser, DbSession
from app.schemas.dashboard import ActivityList, ActivityRead
from app.schemas.jobs import JobRunList, JobRunRead
from app.services import activity_service, job_service

router = APIRouter(tags=["activity"])


@router.get("/activity", response_model=ActivityList)
def list_activity(
    db: DbSession,
    user: CurrentUser,
    actor: Annotated[str | None, Query(max_length=40)] = None,
    action: Annotated[str | None, Query(max_length=60)] = None,
    since: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    until: Annotated[AwareDatetime | None, Query(alias="to")] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ActivityList:
    items, total = activity_service.search(
        db,
        user_id=user.id,
        actor=actor,
        action=action,
        since=since,
        until=until,
        query=q,
        limit=limit,
        offset=offset,
    )
    return ActivityList(items=[ActivityRead.model_validate(item) for item in items], total=total)


@router.get("/jobs/runs", response_model=JobRunList)
def job_runs(db: DbSession, user: CurrentUser) -> JobRunList:
    return JobRunList(items=[JobRunRead.model_validate(run) for run in job_service.latest_runs(db)])
