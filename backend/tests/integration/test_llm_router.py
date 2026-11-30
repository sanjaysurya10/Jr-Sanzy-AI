import json
import logging
import uuid
from decimal import Decimal

import pytest
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.llm.budget import BudgetController
from app.llm.errors import (
    AllProvidersFailed,
    BudgetExceeded,
    InvalidModelOutput,
    NoEligibleProvider,
    PermanentProviderError,
    TransientProviderError,
)
from app.llm.prompt_library import PromptLibrary
from app.llm.router import LLMRouter, build_llm_router
from app.llm.types import PromptInput, ProviderChoice, TaskConfig, TaskType
from app.models.activity_log import ActivityLog
from app.models.llm_usage import LlmUsage
from app.models.user import User
from app.services.notification_service import (
    Notification,
    NotificationKind,
    NotificationService,
    SendResult,
)
from tests.llm_fakes import FakeProvider, Hang, Reply

SECRET_PROMPT_WORD = "swordfish-secret"  # noqa: S105
PROMPT = PromptInput(
    "briefing",
    {
        "today": "Monday",
        "overdue": SECRET_PROMPT_WORD,
        "due_today": "none",
        "priority_tasks": "none",
        "pending_decisions": "0",
        "new_emails": "0",
        "yesterday_food": "none",
    },
)
FOOD_PROMPT = PromptInput("food_estimate", {"context": "toast"})
GOOD_JSON = json.dumps({"headline": "Hello", "bullets": ["one", "two"]})
IMAGE = b"\xff\xd8\xff\xe0" + b"0" * 10

CHAIN = (ProviderChoice("primary", "model-a"), ProviderChoice("secondary", "model-b"))
TEST_TASKS = {
    TaskType.BRIEFING: TaskConfig(
        chain=CHAIN, max_output_tokens=500, timeout_seconds=0.2, needs_vision=False
    ),
    TaskType.FOOD_ESTIMATE: TaskConfig(
        chain=CHAIN, max_output_tokens=500, timeout_seconds=0.2, needs_vision=True
    ),
}


class Plan(BaseModel):
    headline: str
    bullets: list[str]


class RecordingChannel:
    name = "recording"

    def __init__(self, *, fails: bool = False) -> None:
        self.sent: list[Notification] = []
        self._fails = fails

    def send(self, db: Session, *, user_id: uuid.UUID, notification: Notification) -> SendResult:
        if self._fails:
            raise RuntimeError("push service down")
        self.sent.append(notification)
        return SendResult(delivered=1)


def make_router(
    session_factory: sessionmaker[Session],
    *providers: FakeProvider,
    channel: RecordingChannel | None = None,
) -> LLMRouter:
    return LLMRouter(
        session_factory=session_factory,
        providers={provider.name: provider for provider in providers},
        budget=BudgetController(),
        prompts=PromptLibrary(),
        tasks=TEST_TASKS,
        notifier=NotificationService([channel]) if channel else None,
        retry_delay_seconds=0,
    )


def usage_rows(db: Session) -> list[LlmUsage]:
    return list(db.scalars(select(LlmUsage).order_by(LlmUsage.created_at, LlmUsage.attempt)))


def activity_actions(db: Session) -> list[str]:
    return list(db.scalars(select(ActivityLog.action).order_by(ActivityLog.created_at)))


def allow_spending(db: Session, user: User) -> None:
    BudgetController().update_limits(db, user.id, daily=Decimal("10"), monthly=Decimal("100"))


def paid(name: str, **kwargs: object) -> FakeProvider:
    return FakeProvider(name, is_free_tier=False, **kwargs)  # type: ignore[arg-type]


# --- Plain success ----------------------------------------------------------------------


async def test_a_successful_call_returns_the_reply_and_records_one_usage_row(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    primary = FakeProvider("primary", script=[Reply("hello", 120, 30, 11)])
    router = make_router(session_factory, primary)

    result = await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert (result.text, result.parsed) == ("hello", None)
    assert (result.provider, result.model) == ("primary", "model-a")
    assert (result.input_tokens, result.output_tokens, result.latency_ms) == (120, 30, 11)
    (row,) = usage_rows(db_session)
    assert (row.task, row.provider, row.model, row.status) == (
        "briefing",
        "primary",
        "model-a",
        "ok",
    )
    assert (row.input_tokens, row.output_tokens, row.latency_ms) == (120, 30, 11)
    assert (row.sensitive, row.attempt, row.error_code) == (False, 1, None)
    assert result.usage_id == row.id
    assert primary.calls[0].json_output is False
    assert primary.calls[0].max_output_tokens == 500


async def test_a_paid_call_records_its_estimate_and_its_actual_cost(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    allow_spending(db_session, user)
    router = make_router(session_factory, paid("primary", estimate="0.003", actual="0.002"))

    result = await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    (row,) = usage_rows(db_session)
    assert (row.estimated_cost_eur, row.actual_cost_eur) == (Decimal("0.003"), Decimal("0.002"))
    assert (result.estimated_cost_eur, result.actual_cost_eur) == (
        Decimal("0.003"),
        Decimal("0.002"),
    )


async def test_the_prompt_text_is_never_stored(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    router = make_router(
        session_factory, FakeProvider("primary", script=[Reply(SECRET_PROMPT_WORD)])
    )

    await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    (row,) = usage_rows(db_session)
    stored = " ".join(str(getattr(row, column.key)) for column in LlmUsage.__table__.columns)
    assert SECRET_PROMPT_WORD not in stored


async def test_the_router_uses_the_filled_in_prompt_file(
    session_factory: sessionmaker[Session], user: User
) -> None:
    primary = FakeProvider("primary")
    router = make_router(session_factory, primary)

    await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert "Today is Monday." in primary.calls[0].prompt
    assert SECRET_PROMPT_WORD in primary.calls[0].prompt


async def test_a_missing_prompt_variable_fails_before_any_call_or_row(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    primary = FakeProvider("primary")
    router = make_router(session_factory, primary)

    with pytest.raises(ValueError, match="missing variable"):
        await router.generate(
            TaskType.BRIEFING, PromptInput("briefing", {}), user_id=user.id, sensitive=False
        )

    assert primary.calls == []
    assert usage_rows(db_session) == []


# --- Structured output ------------------------------------------------------------------


async def test_structured_output_is_parsed_and_the_schema_is_added_to_the_prompt(
    session_factory: sessionmaker[Session], user: User
) -> None:
    primary = FakeProvider("primary", script=[Reply(GOOD_JSON)])
    router = make_router(session_factory, primary)

    result = await router.generate(
        TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False, response_schema=Plan
    )

    assert result.parsed == Plan(headline="Hello", bullets=["one", "two"])
    assert primary.calls[0].json_output is True
    assert "JSON Schema" in primary.calls[0].prompt
    assert '"headline"' in primary.calls[0].prompt


@pytest.mark.parametrize("wrapper", ["```json\n{}\n```", "```\n{}\n```", "  \n{}\n  "])
async def test_markdown_fences_and_whitespace_around_the_json_are_tolerated(
    session_factory: sessionmaker[Session], user: User, wrapper: str
) -> None:
    primary = FakeProvider("primary", script=[Reply(wrapper.replace("{}", GOOD_JSON))])
    router = make_router(session_factory, primary)

    result = await router.generate(
        TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False, response_schema=Plan
    )

    assert isinstance(result.parsed, Plan)
    assert len(primary.calls) == 1


@pytest.mark.parametrize(
    "bad_reply", ["not json at all", '{"headline": 5}', "[]", '{"headline": "x"}']
)
async def test_invalid_output_gets_exactly_one_repair_attempt_that_names_the_problem(
    db_session: Session,
    session_factory: sessionmaker[Session],
    user: User,
    bad_reply: str,
) -> None:
    primary = FakeProvider("primary", script=[Reply(bad_reply, 80, 40), Reply(GOOD_JSON, 90, 45)])
    router = make_router(session_factory, primary)

    result = await router.generate(
        TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False, response_schema=Plan
    )

    assert isinstance(result.parsed, Plan)
    assert len(primary.calls) == 2
    repair_prompt = primary.calls[1].prompt
    assert "rejected" in repair_prompt
    assert repair_prompt.startswith(primary.calls[0].prompt)
    first, second = usage_rows(db_session)
    assert (first.status, first.error_code, first.attempt) == ("error", "INVALID_OUTPUT", 1)
    assert (first.input_tokens, first.output_tokens) == (80, 40)  # the failed call was billed
    assert (second.status, second.error_code, second.attempt) == ("ok", None, 2)
    assert result.usage_id == second.id


async def test_the_repair_prompt_never_repeats_the_rejected_values(
    session_factory: sessionmaker[Session], user: User
) -> None:
    primary = FakeProvider(
        "primary", script=[Reply('{"headline": 1234567, "bullets": "hunter2"}'), Reply(GOOD_JSON)]
    )
    router = make_router(session_factory, primary)

    await router.generate(
        TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False, response_schema=Plan
    )

    assert "1234567" not in primary.calls[1].prompt
    assert "hunter2" not in primary.calls[1].prompt
    assert "headline" in primary.calls[1].prompt


async def test_output_that_is_still_invalid_after_the_repair_raises_and_does_not_fall_back(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    primary = FakeProvider("primary", script=[Reply("nope")])
    secondary = FakeProvider("secondary", script=[Reply(GOOD_JSON)])
    router = make_router(session_factory, primary, secondary)

    with pytest.raises(InvalidModelOutput):
        await router.generate(
            TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False, response_schema=Plan
        )

    assert len(primary.calls) == 2
    assert secondary.calls == []
    assert [(row.status, row.error_code) for row in usage_rows(db_session)] == [
        ("error", "INVALID_OUTPUT"),
        ("error", "INVALID_OUTPUT"),
    ]


# --- Transient failures: retry once, then the next provider ----------------------------


@pytest.mark.parametrize(
    ("failure", "expected_code"),
    [
        (TransientProviderError("HTTP_429", status_code=429), "HTTP_429"),
        (TransientProviderError("HTTP_500", status_code=500), "HTTP_500"),
        (TransientProviderError("HTTP_503", status_code=503), "HTTP_503"),
        (TransientProviderError("CONNECTION_ERROR"), "CONNECTION_ERROR"),
        (TransientProviderError("EMPTY_RESPONSE"), "EMPTY_RESPONSE"),
    ],
)
async def test_a_transient_failure_is_retried_once_on_the_same_provider(
    db_session: Session,
    session_factory: sessionmaker[Session],
    user: User,
    failure: TransientProviderError,
    expected_code: str,
) -> None:
    primary = FakeProvider("primary", script=[failure, Reply("recovered")])
    secondary = FakeProvider("secondary")
    router = make_router(session_factory, primary, secondary)

    result = await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert (result.provider, result.text) == ("primary", "recovered")
    assert len(primary.calls) == 2
    assert secondary.calls == []
    failed, succeeded = usage_rows(db_session)
    assert (failed.status, failed.error_code, failed.attempt) == ("error", expected_code, 1)
    assert (succeeded.status, succeeded.attempt) == ("ok", 2)


async def test_when_the_retry_also_fails_the_next_provider_is_used(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    primary = FakeProvider("primary", script=[TransientProviderError("HTTP_503", status_code=503)])
    secondary = FakeProvider("secondary", script=[Reply("from the backup")])
    router = make_router(session_factory, primary, secondary)

    result = await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert (result.provider, result.model, result.text) == (
        "secondary",
        "model-b",
        "from the backup",
    )
    assert len(primary.calls) == 2
    rows = usage_rows(db_session)
    assert [(row.provider, row.status, row.attempt) for row in rows] == [
        ("primary", "error", 1),
        ("primary", "error", 2),
        ("secondary", "ok", 3),
    ]


async def test_a_call_that_takes_too_long_times_out_and_is_retried_then_falls_back(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    primary = FakeProvider("primary", script=[Hang()])
    secondary = FakeProvider("secondary", script=[Reply("fast")])
    router = make_router(session_factory, primary, secondary)

    result = await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert result.provider == "secondary"
    assert len(primary.calls) == 2
    assert [(row.error_code, row.status) for row in usage_rows(db_session)[:2]] == [
        ("TIMEOUT", "error"),
        ("TIMEOUT", "error"),
    ]


async def test_when_every_provider_keeps_failing_the_router_gives_up(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    failure = TransientProviderError("HTTP_500", status_code=500)
    primary = FakeProvider("primary", script=[failure])
    secondary = FakeProvider("secondary", script=[failure])
    router = make_router(session_factory, primary, secondary)

    with pytest.raises(AllProvidersFailed) as error:
        await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert isinstance(error.value.__cause__, TransientProviderError)
    assert len(primary.calls) == len(secondary.calls) == 2
    assert [row.status for row in usage_rows(db_session)] == ["error"] * 4


# --- Permanent failures: stop ----------------------------------------------------------


@pytest.mark.parametrize(
    "failure",
    [
        PermanentProviderError("HTTP_400", status_code=400),
        PermanentProviderError("HTTP_401", status_code=401),
        PermanentProviderError("HTTP_403", status_code=403),
        PermanentProviderError("CONTENT_REFUSED"),
    ],
)
async def test_a_permanent_failure_stops_everything_without_retry_or_fallback(
    db_session: Session,
    session_factory: sessionmaker[Session],
    user: User,
    failure: PermanentProviderError,
) -> None:
    primary = FakeProvider("primary", script=[failure])
    secondary = FakeProvider("secondary")
    router = make_router(session_factory, primary, secondary)

    with pytest.raises(PermanentProviderError) as error:
        await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert error.value.error_code == failure.error_code
    assert len(primary.calls) == 1
    assert secondary.calls == []
    (row,) = usage_rows(db_session)
    assert (row.status, row.error_code) == ("error", failure.error_code)


async def test_an_unexpected_exception_is_recorded_and_not_swallowed(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    primary = FakeProvider("primary", script=[RuntimeError("boom")])
    router = make_router(session_factory, primary)

    with pytest.raises(RuntimeError, match="boom"):
        await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    (row,) = usage_rows(db_session)
    assert (row.status, row.error_code) == ("error", "UNEXPECTED_ERROR")


# --- Privacy: sensitive data never reaches a free tier ----------------------------------


async def test_sensitive_requests_skip_free_tier_providers(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    allow_spending(db_session, user)
    free = FakeProvider("primary", is_free_tier=True)
    paid_provider = paid("secondary", estimate="0.01", actual="0.005")
    router = make_router(session_factory, free, paid_provider)

    result = await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=True)

    assert result.provider == "secondary"
    assert free.calls == []
    (row,) = usage_rows(db_session)
    assert (row.provider, row.sensitive) == ("secondary", True)


async def test_sensitive_requests_with_only_free_providers_are_blocked_and_logged(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    free = FakeProvider("primary", is_free_tier=True)
    router = make_router(session_factory, free)

    with pytest.raises(NoEligibleProvider):
        await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=True)

    assert free.calls == []
    (row,) = usage_rows(db_session)
    assert (row.status, row.error_code, row.provider) == ("blocked", "NO_ELIGIBLE_PROVIDER", "none")
    assert row.sensitive is True
    assert "budget.blocked" not in activity_actions(db_session)


async def test_non_sensitive_requests_may_use_a_free_tier(
    session_factory: sessionmaker[Session], user: User
) -> None:
    free = FakeProvider("primary", is_free_tier=True)
    router = make_router(session_factory, free)

    result = await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert result.provider == "primary"
    assert len(free.calls) == 1


# --- Vision -----------------------------------------------------------------------------


async def test_photos_skip_providers_that_cannot_see(
    session_factory: sessionmaker[Session], user: User
) -> None:
    blind = FakeProvider("primary", supports_vision=False)
    seeing = FakeProvider("secondary", supports_vision=True)
    router = make_router(session_factory, blind, seeing)

    result = await router.generate(
        TaskType.FOOD_ESTIMATE, FOOD_PROMPT, user_id=user.id, sensitive=False, images=[IMAGE]
    )

    assert result.provider == "secondary"
    assert blind.calls == []
    assert seeing.calls[0].images == [IMAGE]


async def test_a_food_request_without_a_photo_does_not_need_vision(
    session_factory: sessionmaker[Session], user: User
) -> None:
    blind = FakeProvider("primary", supports_vision=False)
    router = make_router(session_factory, blind)

    result = await router.generate(
        TaskType.FOOD_ESTIMATE, FOOD_PROMPT, user_id=user.id, sensitive=False
    )

    assert result.provider == "primary"
    assert blind.calls[0].images is None


async def test_photos_with_no_provider_that_can_see_are_blocked(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    router = make_router(session_factory, FakeProvider("primary", supports_vision=False))

    with pytest.raises(NoEligibleProvider):
        await router.generate(
            TaskType.FOOD_ESTIMATE, FOOD_PROMPT, user_id=user.id, sensitive=False, images=[IMAGE]
        )

    assert [row.error_code for row in usage_rows(db_session)] == ["NO_ELIGIBLE_PROVIDER"]


async def test_photos_for_a_task_that_takes_none_are_a_programming_error(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    primary = FakeProvider("primary")
    router = make_router(session_factory, primary)

    with pytest.raises(ValueError, match="does not accept images"):
        await router.generate(
            TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False, images=[IMAGE]
        )

    assert primary.calls == []
    assert usage_rows(db_session) == []


async def test_providers_that_are_not_configured_are_skipped(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    router = make_router(session_factory)  # no providers at all

    with pytest.raises(NoEligibleProvider):
        await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert [row.status for row in usage_rows(db_session)] == ["blocked"]


# --- Budget: checked before every call -------------------------------------------------


async def test_a_paid_chain_with_a_zero_budget_is_blocked_before_any_call_and_logged(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    expensive = paid("primary", estimate="0.50")
    router = make_router(session_factory, expensive)

    with pytest.raises(BudgetExceeded) as error:
        await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert expensive.calls == []
    assert error.value.task == "briefing"
    (row,) = usage_rows(db_session)
    assert (row.status, row.error_code, row.provider) == ("blocked", "BUDGET_EXCEEDED", "primary")
    assert row.estimated_cost_eur == Decimal("0.50")
    assert activity_actions(db_session).count("budget.blocked") == 1


async def test_a_budget_block_stops_the_chain_even_if_a_free_provider_follows(
    session_factory: sessionmaker[Session], user: User
) -> None:
    expensive = paid("primary", estimate="0.50")
    free_backup = FakeProvider("secondary", is_free_tier=True)
    router = make_router(session_factory, expensive, free_backup)

    with pytest.raises(BudgetExceeded):
        await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert expensive.calls == []
    assert free_backup.calls == []


async def test_a_call_that_fits_the_budget_goes_ahead(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    allow_spending(db_session, user)
    router = make_router(session_factory, paid("primary", estimate="0.50", actual="0.40"))

    result = await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert result.actual_cost_eur == Decimal("0.40")


async def test_the_retry_is_budget_checked_too_and_a_failed_call_still_counts_its_estimate(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    BudgetController().update_limits(db_session, user.id, daily=Decimal("1"), monthly=Decimal("10"))
    flaky = paid(
        "primary",
        estimate="0.60",
        actual="0.60",
        script=[TransientProviderError("HTTP_500", status_code=500), Reply()],
    )
    router = make_router(session_factory, flaky)

    with pytest.raises(BudgetExceeded):
        await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert len(flaky.calls) == 1  # the retry never happened
    assert [row.status for row in usage_rows(db_session)] == ["error", "blocked"]


async def test_the_repair_call_is_budget_checked_too(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    BudgetController().update_limits(db_session, user.id, daily=Decimal("1"), monthly=Decimal("10"))
    provider = paid("primary", estimate="0.60", actual="0.50", script=[Reply("not json")])
    router = make_router(session_factory, provider)

    with pytest.raises(BudgetExceeded):
        await router.generate(
            TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False, response_schema=Plan
        )

    assert len(provider.calls) == 1
    assert [row.status for row in usage_rows(db_session)] == ["error", "blocked"]


async def test_free_calls_always_pass_the_budget_check(
    session_factory: sessionmaker[Session], user: User
) -> None:
    free = FakeProvider("primary", is_free_tier=True, estimate="0")
    router = make_router(session_factory, free)

    for _ in range(3):
        await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert len(free.calls) == 3


# --- Budget block notifications ---------------------------------------------------------


async def test_the_first_block_of_the_day_sends_one_push_naming_the_feature(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    channel = RecordingChannel()
    router = make_router(session_factory, paid("primary", estimate="0.5"), channel=channel)

    for _ in range(3):
        with pytest.raises(BudgetExceeded):
            await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    (notification,) = channel.sent
    assert notification.kind is NotificationKind.BUDGET_BLOCKED
    assert notification.body == "AI budget reached: The daily briefing was blocked."
    assert notification.url == "/settings"
    actions = activity_actions(db_session)
    assert actions.count("budget.blocked") == 3
    assert actions.count("budget.blocked_notified") == 1


async def test_a_push_that_fails_never_hides_the_budget_error(
    session_factory: sessionmaker[Session], user: User, caplog: pytest.LogCaptureFixture
) -> None:
    channel = RecordingChannel(fails=True)
    router = make_router(session_factory, paid("primary", estimate="0.5"), channel=channel)

    with caplog.at_level(logging.WARNING), pytest.raises(BudgetExceeded):
        await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert "budget_blocked_notification_failed" in caplog.text


async def test_without_a_notifier_a_block_is_still_raised_and_logged(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    router = make_router(session_factory, paid("primary", estimate="0.5"))

    with pytest.raises(BudgetExceeded):
        await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert "budget.blocked" in activity_actions(db_session)


# --- Attempt numbering and the real wiring ----------------------------------------------


async def test_attempts_are_numbered_per_request_not_across_requests(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    router = make_router(session_factory, FakeProvider("primary"))

    await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)
    await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert [row.attempt for row in usage_rows(db_session)] == [1, 1]


async def test_the_real_task_configs_have_no_provider_without_a_gemini_key(
    db_session: Session, session_factory: sessionmaker[Session], user: User, settings: Settings
) -> None:
    router = build_llm_router(settings.model_copy(update={"gemini_api_key": ""}), session_factory)

    with pytest.raises(NoEligibleProvider):
        await router.generate(TaskType.BRIEFING, PROMPT, user_id=user.id, sensitive=False)

    assert [row.error_code for row in usage_rows(db_session)] == ["NO_ELIGIBLE_PROVIDER"]


@pytest.mark.parametrize(("tier", "is_free"), [("free", True), ("paid", False)])
def test_a_gemini_key_enables_gemini_with_the_configured_tier(
    session_factory: sessionmaker[Session], settings: Settings, tier: str, is_free: bool
) -> None:
    router = build_llm_router(
        settings.model_copy(update={"gemini_api_key": "key", "gemini_tier": tier}), session_factory
    )

    provider = router._providers["gemini"]
    assert provider.is_free_tier is is_free


async def test_free_tier_gemini_is_never_used_for_sensitive_data_by_default_config(
    db_session: Session, session_factory: sessionmaker[Session], user: User, settings: Settings
) -> None:
    router = build_llm_router(
        settings.model_copy(update={"gemini_api_key": "key", "gemini_tier": "free"}),
        session_factory,
    )

    with pytest.raises(NoEligibleProvider):
        await router.generate(TaskType.EMAIL_TRIAGE, PROMPT, user_id=user.id, sensitive=True)
