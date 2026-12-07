import json
import uuid
from datetime import timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_llm_router
from app.core.errors import AppError
from app.core.rate_limit import RateLimiter
from app.core.time import utc_now
from app.llm.budget import BudgetController
from app.llm.errors import PermanentProviderError
from app.llm.prompt_library import PromptLibrary
from app.llm.router import LLMRouter
from app.llm.types import ProviderChoice, TaskConfig, TaskType
from app.models.assistant_message import AssistantMessage, MessageChannel
from app.models.task import Task, TaskPriority, TaskStatus
from app.models.user import User
from app.schemas.tasks import TaskCreate
from app.services import api_key_service, assistant_service, task_service
from tests.conftest import AuthHeaders
from tests.llm_fakes import FakeProvider, Reply

VOICE_TASKS = {
    TaskType.VOICE_INTENT: TaskConfig(
        chain=(ProviderChoice("fake", "model"),),
        max_output_tokens=500,
        timeout_seconds=1,
        needs_vision=False,
    )
}


def intent_json(intent: str, confidence: float = 0.9, **fields: str) -> str:
    return json.dumps({"intent": intent, "confidence": confidence, **fields})


def build_router(session_factory: sessionmaker[Session], provider: FakeProvider) -> LLMRouter:
    return LLMRouter(
        session_factory=session_factory,
        providers={"fake": provider},
        budget=BudgetController(),
        prompts=PromptLibrary(),
        tasks=VOICE_TASKS,
        retry_delay_seconds=0,
    )


def replying(*texts: str) -> FakeProvider:
    return FakeProvider("fake", script=[Reply(text) for text in texts])


def blocked() -> FakeProvider:
    """A paid provider with the budget at zero: the router blocks every call."""
    return FakeProvider("fake", is_free_tier=False, estimate="0.01")


async def say(
    db: Session,
    router: LLMRouter,
    user: User,
    text: str,
    idempotency_key: str | None = None,
) -> assistant_service.AssistantReply:
    return await assistant_service.handle_message(
        db,
        router,
        user=user,
        text=text,
        channel=MessageChannel.TEXT,
        idempotency_key=idempotency_key,
    )


def tasks_of(db: Session, user: User) -> list[Task]:
    return list(db.scalars(select(Task).where(Task.user_id == user.id)))


async def test_add_task_runs_immediately_and_names_the_action(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    provider = replying(
        intent_json("add_task", title="Email the recruiter", priority="high", due_date="2030-06-11")
    )

    reply = await say(db_session, build_router(session_factory, provider), user, "add it")

    [task] = tasks_of(db_session, user)
    assert (task.title, task.priority) == ("Email the recruiter", TaskPriority.HIGH)
    assert task.due_at is not None
    assert reply.action_id is not None
    assert "Email the recruiter" in reply.reply_text


@pytest.mark.parametrize(
    "answer",
    [
        intent_json("add_task", confidence=0.4, title="x"),
        intent_json("add_task"),
        intent_json("complete_task"),
        intent_json("unknown"),
        intent_json("log_food_text"),
        intent_json("get_briefing"),
        intent_json("generate_briefing"),
    ],
)
async def test_unclear_or_unavailable_commands_change_nothing(
    db_session: Session, session_factory: sessionmaker[Session], user: User, answer: str
) -> None:
    router = build_router(session_factory, replying(answer))

    reply = await say(db_session, router, user, "something")

    assert reply.action_id is None
    assert tasks_of(db_session, user) == []


async def test_complete_task_and_undo(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    task = task_service.create_task(db_session, user_id=user.id, data=TaskCreate(title="Buy milk"))
    router = build_router(session_factory, replying(intent_json("complete_task", title="milk")))

    reply = await say(db_session, router, user, "I bought the milk")

    assert task.status == TaskStatus.DONE
    assert reply.action_id is not None
    assistant_service.undo(db_session, user_id=user.id, action_id=reply.action_id, now=utc_now())
    assert task.status == TaskStatus.TODO


def test_task_search_ignores_filler_words_and_verb_endings(db_session: Session, user: User) -> None:
    task = task_service.create_task(
        db_session, user_id=user.id, data=TaskCreate(title="email the recruiter")
    )

    for words in ("emailing the recruiter", "emailed my recruiter", "the recruiter task"):
        assert task_service.find_open_tasks(db_session, user_id=user.id, words=words) == [task]
    assert task_service.find_open_tasks(db_session, user_id=user.id, words="the") == []


@pytest.mark.parametrize(("titles", "expected"), [([], "couldn't find"), (["a x", "b x"], "Which")])
async def test_complete_task_with_no_or_several_matches(
    db_session: Session,
    session_factory: sessionmaker[Session],
    user: User,
    titles: list[str],
    expected: str,
) -> None:
    for title in titles:
        task_service.create_task(db_session, user_id=user.id, data=TaskCreate(title=title))
    router = build_router(session_factory, replying(intent_json("complete_task", title="x")))

    reply = await say(db_session, router, user, "done with x")

    assert expected in reply.reply_text
    assert reply.action_id is None


async def test_list_today(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    router = build_router(session_factory, replying(intent_json("list_today")))
    empty = await say(db_session, router, user, "anything today?")
    for number in range(4):
        task_service.create_task(
            db_session,
            user_id=user.id,
            data=TaskCreate(title=f"Task {number}", priority=TaskPriority.HIGH),
        )

    full = await say(db_session, router, user, "what do I have")

    assert empty.reply_text == "Nothing urgent today."
    assert full.reply_text.startswith("You have 4 things today")
    assert "1 more" in full.reply_text


@pytest.mark.parametrize(
    "provider",
    [blocked(), FakeProvider("fake", script=[PermanentProviderError("HTTP_400")])],
)
async def test_add_task_still_works_when_ai_is_blocked_or_down(
    db_session: Session,
    session_factory: sessionmaker[Session],
    user: User,
    provider: FakeProvider,
) -> None:
    router = build_router(session_factory, provider)

    reply = await say(db_session, router, user, "add task buy milk")
    other = await say(db_session, router, user, "order a pizza")

    assert [task.title for task in tasks_of(db_session, user)] == ["buy milk"]
    assert reply.action_id is not None
    assert other.reply_text == assistant_service.AI_DOWN_REPLY


@pytest.mark.parametrize("key", [None, "same-key"])
async def test_a_repeated_request_creates_one_row(
    db_session: Session, session_factory: sessionmaker[Session], user: User, key: str | None
) -> None:
    router = build_router(session_factory, replying(intent_json("add_task", title="Once")))

    first = await say(db_session, router, user, "add once", key)
    second = await say(db_session, router, user, "add once", key)

    assert first == second
    assert len(tasks_of(db_session, user)) == 1


async def test_a_failed_command_leaves_no_claim_behind(
    db_session: Session,
    session_factory: sessionmaker[Session],
    user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def explode(*args: object, **kwargs: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(task_service, "create_task", explode)
    router = build_router(session_factory, replying(intent_json("add_task", title="x")))

    with pytest.raises(RuntimeError):
        await say(db_session, router, user, "add x")

    assert list(db_session.scalars(select(AssistantMessage))) == []


async def test_undo_rules(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    router = build_router(
        session_factory,
        replying(intent_json("add_task", title="One"), intent_json("add_task", title="Two")),
    )
    first = await say(db_session, router, user, "add one")
    second = await say(db_session, router, user, "add two")
    assert first.action_id is not None
    assert second.action_id is not None

    with pytest.raises(AppError, match="10 minutes"):
        assistant_service.undo(
            db_session,
            user_id=user.id,
            action_id=first.action_id,
            now=utc_now() + timedelta(minutes=11),
        )
    with pytest.raises(AppError, match="not found"):
        assistant_service.undo(
            db_session, user_id=uuid.uuid4(), action_id=first.action_id, now=utc_now()
        )
    removed = assistant_service.undo(
        db_session, user_id=user.id, action_id=second.action_id, now=utc_now()
    )
    again = assistant_service.undo(
        db_session, user_id=user.id, action_id=second.action_id, now=utc_now()
    )

    assert removed == "Removed the task: Two."
    assert again == "That was already undone."
    assert [task.title for task in tasks_of(db_session, user)] == ["One"]
    [task] = tasks_of(db_session, user)
    task_service.delete_task(db_session, user_id=user.id, task_id=task.id)
    gone = assistant_service.undo(
        db_session, user_id=user.id, action_id=first.action_id, now=utc_now()
    )
    assert gone == "That task is already gone."


async def test_message_undo_and_history_endpoints(
    app: FastAPI,
    client: AsyncClient,
    session_factory: sessionmaker[Session],
    auth_headers: AuthHeaders,
) -> None:
    router = build_router(session_factory, replying(intent_json("add_task", title="Via API")))
    app.dependency_overrides[get_llm_router] = lambda: router
    headers = auth_headers()

    sent = await client.post("/api/v1/assistant/message", json={"text": "add"}, headers=headers)
    action_id = sent.json()["action_id"]
    undone = await client.post(f"/api/v1/assistant/undo/{action_id}", headers=headers)
    history = await client.get("/api/v1/assistant/messages", headers=headers)

    assert (sent.status_code, undone.status_code) == (200, 200)
    [item] = history.json()["items"]
    assert item["undone_at"] is not None


async def test_api_key_lifecycle(
    app: FastAPI,
    client: AsyncClient,
    session_factory: sessionmaker[Session],
    auth_headers: AuthHeaders,
) -> None:
    router = build_router(session_factory, replying(intent_json("list_today")))
    app.dependency_overrides[get_llm_router] = lambda: router
    app.state.rate_limiter = RateLimiter(limit=1)
    headers = auth_headers()

    created = await client.post(
        "/api/v1/api-keys",
        json={"name": "Siri", "scopes": ["assistant:write"]},
        headers=headers,
    )
    key = created.json()["key"]
    listed = await client.get("/api/v1/api-keys", headers=headers)
    key_headers = {"X-API-Key": key}
    body = {"text": "what's on today", "channel": "siri"}
    used = await client.post("/api/v1/assistant/message", json=body, headers=key_headers)
    limited = await client.post("/api/v1/assistant/message", json=body, headers=key_headers)
    history = await client.get("/api/v1/assistant/messages", headers=key_headers)
    key_id = created.json()["id"]
    revoked = await client.delete(f"/api/v1/api-keys/{key_id}", headers=headers)
    repeated = await client.delete(f"/api/v1/api-keys/{key_id}", headers=headers)
    refused = await client.post("/api/v1/assistant/message", json=body, headers=key_headers)
    missing = await client.delete(f"/api/v1/api-keys/{uuid.uuid4()}", headers=headers)

    assert key.startswith("jrs_live_")
    assert "key" not in listed.json()["items"][0]
    assert (used.status_code, limited.status_code) == (200, 429)
    # A key can send commands but cannot read history.
    assert history.status_code == 401
    assert (revoked.status_code, repeated.status_code) == (204, 204)
    assert (refused.status_code, missing.status_code) == (401, 404)


def test_only_the_hash_is_stored(db_session: Session, user: User) -> None:
    api_key, raw_key = api_key_service.create_key(
        db_session, user_id=user.id, name="k", scopes=["assistant:write"]
    )

    assert api_key.key_hash == api_key_service.hash_key(raw_key)
    assert raw_key not in (api_key.key_hash, api_key.key_prefix)
    with pytest.raises(AppError):
        api_key_service.authenticate(db_session, raw_key=raw_key, scope="food:write")
