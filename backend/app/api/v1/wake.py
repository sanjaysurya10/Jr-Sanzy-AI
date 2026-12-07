import asyncio
import logging
import uuid
from typing import Annotated

import anyio.to_thread
from fastapi import APIRouter, Depends, Request

from app.api.deps import (
    AppSettings,
    CurrentUser,
    DbSession,
    LlmRouterDep,
    WakeUser,
    get_notification_service,
)
from app.core.time import utc_now
from app.llm.router import LLMRouter
from app.models.user import User
from app.schemas.wake import (
    WakeEventList,
    WakeEventRead,
    WakeResult,
    WakeSignal,
    WakeStatus,
)
from app.services import briefing_service, dashboard_service, wake_service
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/wake", tags=["wake"])

BRIEFING_WAIT_SECONDS = 20.0
_running: set[asyncio.Task[str]] = set()


async def _brief(
    request: Request, llm: LLMRouter, notifier: NotificationService, user_id: uuid.UUID
) -> str:
    # Its own session: it may still be working after the request has been answered.
    with request.app.state.session_factory() as db:
        user = db.get_one(User, user_id)
        briefing = await briefing_service.generate(db, llm, notifier, user=user, trigger="wake")
        return briefing.headline


async def _headline_within_limit(task: "asyncio.Task[str]") -> str | None:
    done, _ = await asyncio.wait({task}, timeout=BRIEFING_WAIT_SECONDS)
    if not done or task.exception() is not None:
        return None
    return task.result()


def _log_failure(task: "asyncio.Task[str]") -> None:
    _running.discard(task)
    if not task.cancelled() and (error := task.exception()) is not None:
        logger.error("briefing_failed", extra={"error_type": type(error).__name__})


@router.post("/signal", response_model=WakeResult)
async def signal(
    request: Request,
    db: DbSession,
    user: WakeUser,
    data: WakeSignal,
    llm: LlmRouterDep,
    settings: AppSettings,
    notifier: Annotated[NotificationService, Depends(get_notification_service)],
) -> WakeResult:
    def save() -> tuple[WakeResult, bool]:
        now = utc_now()
        event = wake_service.record_signal(db, user=user, data=data, now=now)
        result = WakeResult(status=WakeStatus(event.status), reason=event.reason)
        if data.include_greeting:
            result.should_speak = wake_service.claim_greeting(db, user=user, event=event, now=now)
            result.greeting_text = dashboard_service.build_greeting(user, now=now).text
            result.dashboard_url = settings.app_url
        db.commit()
        existing = briefing_service.current(
            db, user_id=user.id, day=briefing_service.today_for(user, now)
        )
        if existing is not None and data.include_greeting:
            result.briefing_headline = existing.headline
        return result, existing is None

    result, needs_briefing = await anyio.to_thread.run_sync(save)
    if result.status == WakeStatus.CONFIRMED and needs_briefing:
        task = asyncio.create_task(_brief(request, llm, notifier, user.id))
        _running.add(task)
        task.add_done_callback(_log_failure)
        headline = await _headline_within_limit(task)
        if data.include_greeting:
            result.briefing_headline = headline
    return result


@router.get("/events", response_model=WakeEventList)
def events(db: DbSession, user: CurrentUser) -> WakeEventList:
    return WakeEventList(
        items=[
            WakeEventRead.model_validate(event)
            for event in wake_service.recent_events(db, user_id=user.id)
        ],
        typical_wake_time=wake_service.typical_wake_time(db, user=user),
    )
