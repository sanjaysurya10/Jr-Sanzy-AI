import json
from datetime import UTC, datetime, time, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_llm_router
from app.core.config import Settings
from app.llm.budget import BudgetController
from app.llm.errors import PermanentProviderError
from app.llm.prompt_library import PromptLibrary
from app.llm.router import LLMRouter
from app.llm.types import ProviderChoice, TaskConfig, TaskType
from app.models.assistant_message import AssistantMessage, MessageChannel
from app.models.briefing import Briefing
from app.models.task import TaskPriority, TaskSource
from app.models.user import User
from app.models.user_settings import UserSettings
from app.schemas.tasks import TaskCreate
from app.schemas.wake import SignalType, WakeSignal, WakeStatus
from app.services import (
    assistant_service,
    briefing_service,
    job_service,
    retention_service,
    task_service,
    wake_service,
)
from app.services.notification_service import NotificationService, SendResult
from tests.conftest import AuthHeaders
from tests.llm_fakes import FakeProvider, Reply

BRIEF = json.dumps({"headline": "Start with the CV.", "bullets": ["CV"], "full_text": "Do it."})


def router_for(factory: sessionmaker[Session], provider: FakeProvider) -> LLMRouter:
    config = TaskConfig(
        chain=(ProviderChoice("fake", "model"),),
        max_output_tokens=500,
        timeout_seconds=1,
        needs_vision=False,
    )
    return LLMRouter(
        session_factory=factory,
        providers={"fake": provider},
        budget=BudgetController(),
        prompts=PromptLibrary(),
        tasks={TaskType.BRIEFING: config, TaskType.VOICE_INTENT: config},
        retry_delay_seconds=0,
    )


class Notices(NotificationService):
    def __init__(self) -> None:
        super().__init__([])
        self.sent: list[str] = []

    def send(self, db: Session, **message: Any) -> SendResult:
        self.sent.append(message["kind"].value)
        return SendResult(delivered=1)


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2030, 1, 15, hour, minute, tzinfo=UTC)  # Dublin is on UTC in January.


def send(db: Session, user: User, signal: SignalType, moment: datetime) -> str:
    event = wake_service.record_signal(
        db, user=user, data=WakeSignal(signal_type=signal, occurred_at=moment), now=moment
    )
    return event.status


OFF = SignalType.SLEEP_FOCUS_OFF


@pytest.mark.parametrize(
    ("signals", "expected"),
    [
        ([(OFF, at(8))], ["confirmed"]),
        ([(OFF, at(5))], ["tentative"]),
        ([(OFF, at(5)), (OFF, at(5, 10))], ["tentative", "tentative"]),
        ([(OFF, at(4)), (SignalType.ALARM_STOPPED, at(4, 40))], ["tentative", "confirmed"]),
        ([(OFF, at(5)), (SignalType.LAPTOP_UNLOCK, at(5, 31))], ["tentative", "confirmed"]),
        ([(SignalType.SLEEP_FOCUS_ON, at(5)), (OFF, at(7))], ["sleep", "tentative"]),
        ([(OFF, at(8)), (OFF, at(9))], ["confirmed", "ignored"]),
        ([(SignalType.MANUAL, at(3))], ["confirmed"]),
    ],
    ids=[
        "morning",
        "5am-call",
        "too-soon",
        "gap",
        "after-earliest",
        "short-sleep",
        "twice",
        "manual",
    ],
)
def test_wake_rules(
    db_session: Session, user: User, signals: list[Any], expected: list[str]
) -> None:
    assert [send(db_session, user, kind, moment) for kind, moment in signals] == expected


def test_typical_wake_time_and_implausible_timestamps(db_session: Session, user: User) -> None:
    assert wake_service.typical_wake_time(db_session, user=user) is None
    send(db_session, user, SignalType.MANUAL, at(7, 15))

    old = wake_service.record_signal(
        db_session,
        user=user,
        data=WakeSignal(signal_type=OFF, occurred_at=at(8) - timedelta(days=3)),
        now=at(8),
    )

    assert old.occurred_at == at(8)
    assert wake_service.typical_wake_time(db_session, user=user) == "07:15"
    assert len(wake_service.recent_events(db_session, user_id=user.id)) == 2


def test_greeting_once_a_day_not_when_quiet_or_disabled(db_session: Session, user: User) -> None:
    def claim(moment: datetime) -> bool:
        event = wake_service.record_signal(
            db_session,
            user=user,
            data=WakeSignal(signal_type=SignalType.LAPTOP_UNLOCK, occurred_at=moment),
            now=moment,
        )
        return wake_service.claim_greeting(db_session, user=user, event=event, now=moment)

    assert not claim(at(3))  # quiet hours
    settings = db_session.scalars(select(UserSettings)).one()
    settings.laptop_greeting_enabled = False
    assert not claim(at(8))
    settings.laptop_greeting_enabled = True
    assert (claim(at(9)), claim(at(10))) == (True, False)


async def test_one_briefing_a_day_and_regenerate_keeps_history(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    task_service.create_task(
        db_session,
        user_id=user.id,
        data=TaskCreate(title="Send CV", priority=TaskPriority.HIGH),
    )
    task_service.create_task(
        db_session,
        user_id=user.id,
        data=TaskCreate(title="Follow up: secret subject", priority=TaskPriority.HIGH),
        source=TaskSource.EMAIL,
    )
    provider = FakeProvider("fake", script=[Reply(BRIEF)])
    llm = router_for(session_factory, provider)
    notices = Notices()

    first = await briefing_service.generate(db_session, llm, notices, user=user, trigger="wake")
    again = await briefing_service.generate(db_session, llm, notices, user=user, trigger="wake")
    newer = await briefing_service.generate(
        db_session, llm, notices, user=user, trigger="manual", replace=True
    )

    assert (first.id, first.source, newer.version) == (again.id, "ai", 2)
    assert notices.sent == ["briefing_ready", "briefing_ready"]
    assert "Send CV" in provider.calls[0].prompt
    assert "secret subject" not in provider.calls[0].prompt
    assert len(briefing_service.history(db_session, user_id=user.id)) == 2


async def test_blocked_ai_still_gives_a_briefing_and_fallback_job(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    task_service.create_task(
        db_session, user_id=user.id, data=TaskCreate(title="Pay rent", due_at=datetime.now(UTC))
    )
    llm = router_for(
        session_factory, FakeProvider("fake", script=[PermanentProviderError("HTTP_400")])
    )
    settings = db_session.scalars(select(UserSettings)).one()
    settings.briefing_fallback_time = time(23, 59)

    early = await job_service.briefing_fallback(db_session, llm, Notices(), now=at(8))
    settings.briefing_fallback_time = time(0)
    due = await job_service.briefing_fallback(db_session, llm, Notices())
    repeat = await job_service.briefing_fallback(db_session, llm, Notices())

    assert [run.counts["generated"] for run in (early, due, repeat)] == [0, 1, 0]
    briefing = db_session.scalars(select(Briefing)).one()
    assert (briefing.source, briefing.bullets) == ("fallback", ["Pay rent"])


async def test_voice_asks_for_the_briefing(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    intent = json.dumps({"intent": "get_briefing", "confidence": 0.9})
    llm = router_for(session_factory, FakeProvider("fake", script=[Reply(intent), Reply(BRIEF)]))

    reply = await assistant_service.handle_message(
        db_session, llm, user=user, text="brief me", channel=MessageChannel.TEXT
    )

    assert reply.reply_text == "Start with the CV."


def test_retention_removes_old_text(db_session: Session, user: User) -> None:
    db_session.add(
        AssistantMessage(
            user_id=user.id,
            text="old words",
            channel="text",
            created_at=datetime.now(UTC) - timedelta(days=31),
        )
    )
    db_session.flush()

    assert retention_service.clean_up(db_session, now=datetime.now(UTC))["messages"] == 1
    assert job_service.clean_up(db_session).counts["messages"] == 0


async def test_endpoints_with_a_wake_key(
    app: FastAPI,
    client: AsyncClient,
    session_factory: sessionmaker[Session],
    auth_headers: AuthHeaders,
    settings: Settings,
) -> None:
    llm = router_for(session_factory, FakeProvider("fake", script=[Reply(BRIEF)]))
    app.dependency_overrides[get_llm_router] = lambda: llm
    app.state.session_factory = session_factory
    settings.job_secret = "job-secret"  # noqa: S105
    headers = auth_headers()
    api = "/api/v1"
    empty = await client.get(f"{api}/briefing/today", headers=headers)
    key = await client.post(
        f"{api}/api-keys", json={"name": "Wake", "scopes": ["wake:write"]}, headers=headers
    )
    key_headers = {"X-API-Key": key.json()["key"]}

    woke = await client.post(
        f"{api}/wake/signal",
        json={"signal_type": "manual", "include_greeting": True},
        headers=key_headers,
    )
    today = await client.get(f"{api}/briefing/today", headers=headers)
    remade = await client.post(f"{api}/briefing/generate", headers=headers)
    past = await client.get(f"{api}/briefing/history", headers=headers)
    events = await client.get(f"{api}/wake/events", headers=headers)
    dashboard = await client.get(f"{api}/dashboard", headers=headers)
    secret = {"X-Job-Secret": "job-secret"}
    fallback = await client.post(f"{api}/jobs/briefing-fallback", headers=secret)
    cleanup = await client.post(f"{api}/jobs/retention-cleanup", headers=secret)

    assert empty.json()["briefing"] is None
    assert woke.json()["status"] == WakeStatus.CONFIRMED
    assert woke.json()["briefing_headline"] == "Start with the CV."
    assert woke.json()["dashboard_url"] == settings.app_url
    assert today.json()["briefing"]["headline"] == "Start with the CV."
    assert (remade.json()["version"], len(past.json()["items"])) == (2, 2)
    assert events.json()["typical_wake_time"] is not None
    assert dashboard.json()["briefing"]["version"] == 2
    assert (fallback.status_code, cleanup.status_code) == (200, 200)
