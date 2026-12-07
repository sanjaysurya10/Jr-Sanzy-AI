from datetime import date

import pytest

from app.core.rate_limit import RateLimiter
from app.models.task import TaskPriority
from app.schemas.assistant import Intent
from app.services import voice_rules

TODAY = date(2030, 6, 10)


def test_add_task() -> None:
    intent = voice_rules.parse("Add task buy milk.", today=TODAY)

    assert (intent.intent, intent.title, intent.due_date) == (Intent.ADD_TASK, "buy milk", None)


def test_add_task_with_priority_and_day() -> None:
    intent = voice_rules.parse(
        "add a high priority task to email the recruiter tomorrow", today=TODAY
    )

    assert intent.title == "email the recruiter"
    assert intent.priority == TaskPriority.HIGH
    assert intent.due_date == date(2030, 6, 11)


@pytest.mark.parametrize("command", ["add task", "add task today"])
def test_add_task_without_a_title(command: str) -> None:
    assert voice_rules.parse(command, today=TODAY).title is None


@pytest.mark.parametrize(
    "command",
    ["What's on today?", "what\u2019s on today", "what is due today", "What do I have today"],
)
def test_list_today(command: str) -> None:
    assert voice_rules.parse(command, today=TODAY).intent == Intent.LIST_TODAY


def test_anything_else_is_unknown() -> None:
    assert voice_rules.parse("order a pizza", today=TODAY).intent == Intent.UNKNOWN


def test_rate_limiter_allows_the_limit_per_window_and_key() -> None:
    now = [0.0]
    limiter = RateLimiter(limit=2, window_seconds=60, clock=lambda: now[0])

    assert [limiter.allow("a"), limiter.allow("a"), limiter.allow("a")] == [True, True, False]
    assert limiter.allow("b")
    now[0] = 60.0
    assert limiter.allow("a")
