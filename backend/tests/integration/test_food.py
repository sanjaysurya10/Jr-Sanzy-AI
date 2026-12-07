import io
import json
import uuid
from datetime import UTC, date, datetime

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_llm_router
from app.core.errors import AppError
from app.llm.budget import BudgetController
from app.llm.errors import PermanentProviderError
from app.llm.prompt_library import PromptLibrary
from app.llm.router import LLMRouter
from app.llm.types import ProviderChoice, TaskConfig, TaskType
from app.models.assistant_message import MessageChannel
from app.models.food_log import FoodLog
from app.models.user import User
from app.schemas.food import FoodItem, FoodLogCreate, FoodLogUpdate
from app.services import assistant_service, food_service, image_service
from tests.conftest import AuthHeaders
from tests.llm_fakes import FakeProvider, Reply

CONFIG = TaskConfig(
    chain=(ProviderChoice("fake", "model"),),
    max_output_tokens=500,
    timeout_seconds=1,
    needs_vision=True,
)
ITEM = {"name": "toast", "calories_kcal": 200, "protein_g": 6}
MEAL = json.dumps({"items": [ITEM, {"name": "egg", "calories_kcal": 80, "protein_g": 7}]})
NOTHING = json.dumps({"items": []})


def photo(image_format: str = "PNG", size: tuple[int, int] = (2000, 1000)) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", size, "orange").save(output, format=image_format)
    return output.getvalue()


def build_router(session_factory: sessionmaker[Session], provider: FakeProvider) -> LLMRouter:
    return LLMRouter(
        session_factory=session_factory,
        providers={"fake": provider},
        budget=BudgetController(),
        prompts=PromptLibrary(),
        tasks={TaskType.FOOD_ESTIMATE: CONFIG, TaskType.VOICE_INTENT: CONFIG},
        retry_delay_seconds=0,
    )


def logs(db: Session) -> list[FoodLog]:
    return list(db.scalars(select(FoodLog)))


@pytest.mark.parametrize("image_format", ["JPEG", "PNG", "HEIF"])
def test_photos_become_small_jpegs(image_format: str) -> None:
    result = image_service.to_model_jpeg(photo(image_format))

    with Image.open(io.BytesIO(result)) as image:
        assert image.format == "JPEG"
        assert max(image.size) == 1024


@pytest.mark.parametrize(
    "data",
    [b"", b"not an image", photo("GIF"), b"x" * (image_service.MAX_UPLOAD_BYTES + 1)],
    ids=["empty", "text", "gif", "too-big"],
)
def test_bad_uploads_are_rejected(data: bytes) -> None:
    with pytest.raises(AppError) as error:
        image_service.to_model_jpeg(data)

    assert error.value.status_code == 422


async def test_a_photo_is_estimated_logged_and_summarised(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    provider = FakeProvider("fake", script=[Reply(MEAL)])

    result = await food_service.log_photo(
        db_session, build_router(session_factory, provider), user=user, data=photo()
    )

    assert result.totals is not None
    assert (result.totals.calories_kcal, result.totals.protein_g) == (280, 13)
    assert result.summary_text == "About 280 kcal, 13 g protein. Today: 280 kcal."
    assert provider.calls[0].images is not None
    [log] = logs(db_session)
    assert log.source == "photo"
    assert log.image_sha256 is not None


@pytest.mark.parametrize("key", [None, "same-key"])
async def test_the_same_photo_twice_makes_one_row(
    db_session: Session, session_factory: sessionmaker[Session], user: User, key: str | None
) -> None:
    router = build_router(session_factory, FakeProvider("fake", script=[Reply(MEAL)]))
    data = photo()

    first = await food_service.log_photo(
        db_session, router, user=user, data=data, idempotency_key=key
    )
    second = await food_service.log_photo(
        db_session, router, user=user, data=data, idempotency_key=key
    )

    assert first.id == second.id
    assert len(logs(db_session)) == 1


async def test_a_key_can_be_reused_after_its_entry_is_deleted(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    provider = FakeProvider("fake", script=[Reply(MEAL), Reply(MEAL)])
    router = build_router(session_factory, provider)
    first = await food_service.log_photo(
        db_session, router, user=user, data=photo(), idempotency_key="k"
    )
    assert first.id is not None
    food_service.delete_log(db_session, user_id=user.id, log_id=first.id)

    second = await food_service.log_photo(
        db_session, router, user=user, data=photo(), idempotency_key="k"
    )

    assert second.id != first.id
    assert len(logs(db_session)) == 1


async def test_no_food_saves_nothing(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    router = build_router(session_factory, FakeProvider("fake", script=[Reply(NOTHING)]))

    result = await food_service.log_photo(db_session, router, user=user, data=photo())

    assert (result.id, result.summary_text) == (None, food_service.NO_FOOD_REPLY)
    assert logs(db_session) == []


async def test_ai_failure_is_an_api_error(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    provider = FakeProvider("fake", script=[PermanentProviderError("HTTP_400")])

    with pytest.raises(AppError) as error:
        await food_service.log_photo(
            db_session, build_router(session_factory, provider), user=user, data=photo()
        )

    assert error.value.status_code == 503


def test_manual_entry_edit_delete_and_local_days(db_session: Session, user: User) -> None:
    # 23:30 UTC in June is already the next day in Dublin.
    log = food_service.create_manual(
        db_session,
        user_id=user.id,
        data=FoodLogCreate(
            items=[FoodItem(name="rice", calories_kcal=300)],
            eaten_at=datetime(2030, 6, 10, 23, 30, tzinfo=UTC),
        ),
    )

    assert food_service.list_logs(
        db_session, user=user, first=date(2030, 6, 11), last=date(2030, 6, 11)
    ) == [log]
    food_service.update_log(
        db_session,
        user_id=user.id,
        log_id=log.id,
        data=FoodLogUpdate(
            items=[FoodItem(name="rice", calories_kcal=450)],
            note="big bowl",
            eaten_at=datetime(2030, 6, 11, 12, tzinfo=UTC),
        ),
    )
    summary = food_service.day_summary(db_session, user=user, day=date(2030, 6, 11))
    assert (summary.totals.calories_kcal, log.note) == (450, "big bowl")
    with pytest.raises(AppError):
        food_service.delete_log(db_session, user_id=uuid.uuid4(), log_id=log.id)
    food_service.delete_log(db_session, user_id=user.id, log_id=log.id)
    assert logs(db_session) == []


@pytest.mark.parametrize(
    ("answers", "expected", "count"),
    [([MEAL], "About 280 kcal", 1), ([NOTHING], "What did you eat?", 0), (["junk"], "couldn't", 0)],
)
async def test_food_by_voice_and_undo(
    db_session: Session,
    session_factory: sessionmaker[Session],
    user: User,
    answers: list[str],
    expected: str,
    count: int,
) -> None:
    intent = json.dumps({"intent": "log_food_text", "confidence": 0.9})
    provider = FakeProvider("fake", script=[Reply(intent), *(Reply(text) for text in answers)])

    reply = await assistant_service.handle_message(
        db_session,
        build_router(session_factory, provider),
        user=user,
        text="I had toast and an egg",
        channel=MessageChannel.TEXT,
    )

    assert expected in reply.reply_text
    assert len(logs(db_session)) == count
    if reply.action_id is not None:
        now = datetime.now(UTC)
        undone = assistant_service.undo(
            db_session, user_id=user.id, action_id=reply.action_id, now=now
        )
        assert undone == "Removed the food entry."
        assert logs(db_session) == []


async def test_food_endpoints_targets_and_key_scopes(
    app: FastAPI,
    client: AsyncClient,
    session_factory: sessionmaker[Session],
    auth_headers: AuthHeaders,
) -> None:
    router = build_router(session_factory, FakeProvider("fake", script=[Reply(MEAL)]))
    app.dependency_overrides[get_llm_router] = lambda: router
    headers = auth_headers()
    await client.get("/api/v1/me", headers=headers)

    targets = await client.patch("/api/v1/settings", json={"calorie_target": 2200}, headers=headers)
    created = await client.post(
        "/api/v1/api-keys", json={"name": "Food", "scopes": ["food:write"]}, headers=headers
    )
    key_headers = {"X-API-Key": created.json()["key"]}
    files = {"image": ("meal.png", photo(), "image/png")}
    uploaded = await client.post("/api/v1/food/photo", files=files, headers=key_headers)
    wrong_scope = await client.post(
        "/api/v1/assistant/message", json={"text": "hi"}, headers=key_headers
    )
    manual = await client.post("/api/v1/food", json={"items": [ITEM]}, headers=headers)
    entry_id = manual.json()["id"]
    edited = await client.patch(f"/api/v1/food/{entry_id}", json={"note": "late"}, headers=headers)
    listed = await client.get("/api/v1/food", headers=headers)
    other_day = await client.get("/api/v1/food?from=2020-01-01&to=2020-01-02", headers=headers)
    summary = await client.get("/api/v1/food/summary", headers=headers)
    dashboard = await client.get("/api/v1/dashboard", headers=headers)
    deleted = await client.delete(f"/api/v1/food/{entry_id}", headers=headers)
    await client.delete(f"/api/v1/api-keys/{created.json()['id']}", headers=headers)
    revoked = await client.post("/api/v1/food/photo", files=files, headers=key_headers)
    read_settings = await client.get("/api/v1/settings", headers=headers)

    assert targets.json()["calorie_target"] == 2200
    assert uploaded.json()["summary_text"].endswith("Today: 280 / 2,200 kcal.")
    assert (wrong_scope.status_code, revoked.status_code) == (401, 401)
    assert edited.json()["note"] == "late"
    assert (len(listed.json()["items"]), other_day.json()["items"]) == (2, [])
    assert summary.json()["totals"]["calories_kcal"] == 480
    assert dashboard.json()["food"]["calorie_target"] == 2200
    assert deleted.status_code == 204
    assert read_settings.json()["calorie_target"] == 2200
    assert read_settings.json()["protein_target_g"] is None
