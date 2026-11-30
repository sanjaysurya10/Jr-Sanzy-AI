from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm import pricing
from app.models.activity_log import ActivityLog
from app.models.budget_change import BudgetChange
from app.models.llm_usage import LlmUsage
from tests.conftest import AuthHeaders

SUMMARY_URL = "/api/v1/usage/summary"
LIST_URL = "/api/v1/usage"
BUDGET_URL = "/api/v1/settings/budget"


async def current_user(client: AsyncClient, headers: dict[str, str]) -> str:
    response = await client.get("/api/v1/me", headers=headers)
    return str(response.json()["id"])


def add_usage(
    db: Session,
    user_id: str,
    *,
    task: str = "briefing",
    provider: str = "gemini",
    status: str = "ok",
    estimated: str = "0",
    actual: str | None = "0",
    created_at: datetime | None = None,
) -> LlmUsage:
    row = LlmUsage(
        user_id=user_id,
        task=task,
        provider=provider,
        model="gemini-3.5-flash-lite",
        status=status,
        sensitive=False,
        attempt=1,
        input_tokens=10,
        output_tokens=5,
        estimated_cost_eur=Decimal(estimated),
        actual_cost_eur=None if actual is None else Decimal(actual),
        latency_ms=120,
        **({"created_at": created_at} if created_at else {}),
    )
    db.add(row)
    db.flush()
    return row


# --- Summary ----------------------------------------------------------------------------


async def test_a_new_users_summary_is_empty_and_free_tier_only(
    client: AsyncClient, auth_headers: AuthHeaders
) -> None:
    response = await client.get(SUMMARY_URL, headers=auth_headers())

    assert response.status_code == 200
    body = response.json()
    assert body["spent_today_eur"] == body["spent_month_eur"] == 0
    assert body["daily_limit_eur"] == body["monthly_limit_eur"] == 0
    assert body["calls_today"] == body["calls_month"] == 0
    assert body["calls_by_task"] == [] and body["calls_by_provider"] == []
    assert body["free_tier_only"] is True


async def test_the_summary_reports_spend_calls_and_limits(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    headers = auth_headers()
    user_id = await current_user(client, headers)
    await client.patch(
        BUDGET_URL, json={"daily_limit_eur": "2", "monthly_limit_eur": "20"}, headers=headers
    )
    add_usage(db_session, user_id, task="briefing", estimated="0.50", actual="0.25")
    add_usage(db_session, user_id, task="briefing", status="error", estimated="0.10", actual=None)
    add_usage(db_session, user_id, task="food_estimate", provider="other", actual="0.05")

    body = (await client.get(SUMMARY_URL, headers=headers)).json()

    assert body["spent_today_eur"] == pytest.approx(0.40)
    assert body["spent_month_eur"] == pytest.approx(0.40)
    assert (body["daily_limit_eur"], body["monthly_limit_eur"]) == (2.0, 20.0)
    assert body["free_tier_only"] is False
    assert (body["calls_today"], body["calls_month"]) == (3, 3)
    assert body["calls_by_task"] == [
        {"name": "briefing", "calls": 2},
        {"name": "food_estimate", "calls": 1},
    ]
    assert body["calls_by_provider"] == [
        {"name": "gemini", "calls": 2},
        {"name": "other", "calls": 1},
    ]


async def test_blocked_attempts_are_not_counted_as_calls(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    headers = auth_headers()
    user_id = await current_user(client, headers)
    add_usage(db_session, user_id, status="blocked", estimated="5")

    body = (await client.get(SUMMARY_URL, headers=headers)).json()

    assert (body["calls_today"], body["calls_by_task"], body["spent_today_eur"]) == (0, [], 0)


async def test_the_summary_only_shows_the_callers_own_usage(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    other_id = await current_user(client, auth_headers(subject="other"))
    add_usage(db_session, other_id, estimated="9", actual="9")

    body = (await client.get(SUMMARY_URL, headers=auth_headers(subject="me"))).json()

    assert (body["spent_today_eur"], body["calls_today"]) == (0, 0)


async def test_the_summary_shows_when_prices_were_last_checked_and_whether_that_is_stale(
    client: AsyncClient, auth_headers: AuthHeaders
) -> None:
    body = (await client.get(SUMMARY_URL, headers=auth_headers())).json()

    assert body["pricing_last_verified"] == pricing.PRICING_LAST_VERIFIED.isoformat()
    expected_stale = pricing.is_pricing_stale(datetime.now(UTC).date())
    assert body["pricing_is_stale"] is expected_stale


# --- Usage list -------------------------------------------------------------------------


async def test_the_usage_list_is_newest_first_with_every_field(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    headers = auth_headers()
    user_id = await current_user(client, headers)
    add_usage(db_session, user_id, task="briefing", created_at=datetime(2026, 1, 1, tzinfo=UTC))
    add_usage(
        db_session,
        user_id,
        task="food_estimate",
        status="error",
        actual=None,
        created_at=datetime(2026, 1, 2, tzinfo=UTC),
    )

    body = (await client.get(LIST_URL, headers=headers)).json()

    assert [row["task"] for row in body["items"]] == ["food_estimate", "briefing"]
    assert body["next_cursor"] is None
    newest = body["items"][0]
    assert set(newest) == {
        "id",
        "created_at",
        "task",
        "provider",
        "model",
        "input_tokens",
        "output_tokens",
        "estimated_cost_eur",
        "actual_cost_eur",
        "latency_ms",
        "status",
        "error_code",
        "sensitive",
        "attempt",
    }
    assert (newest["status"], newest["actual_cost_eur"], newest["latency_ms"]) == (
        "error",
        None,
        120,
    )


async def test_the_usage_list_pages_through_every_row_once(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    headers = auth_headers()
    user_id = await current_user(client, headers)
    for day in range(1, 6):
        add_usage(
            db_session, user_id, task=f"task-{day}", created_at=datetime(2026, 1, day, tzinfo=UTC)
        )

    seen: list[str] = []
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = (await client.get(LIST_URL, params=params, headers=headers)).json()
        seen.extend(row["task"] for row in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break

    assert seen == ["task-5", "task-4", "task-3", "task-2", "task-1"]


async def test_the_usage_list_never_shows_other_users_rows(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    other_id = await current_user(client, auth_headers(subject="other"))
    add_usage(db_session, other_id)

    body = (await client.get(LIST_URL, headers=auth_headers(subject="me"))).json()

    assert body == {"items": [], "next_cursor": None}


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"cursor": "garbage"}])
async def test_the_usage_list_rejects_bad_paging(
    client: AsyncClient, auth_headers: AuthHeaders, params: dict[str, Any]
) -> None:
    response = await client.get(LIST_URL, params=params, headers=auth_headers())

    assert response.status_code == 422


# --- Changing the budget ----------------------------------------------------------------


async def test_the_budget_can_be_changed_with_a_user_token(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    response = await client.patch(
        BUDGET_URL,
        json={"daily_limit_eur": "1.50", "monthly_limit_eur": 15},
        headers=auth_headers(),
    )

    assert response.status_code == 200
    assert response.json() == {"daily_limit_eur": 1.5, "monthly_limit_eur": 15.0}
    change = db_session.scalars(select(BudgetChange)).one()
    assert (change.new_daily, change.new_monthly) == (Decimal("1.5"), Decimal(15))
    assert "budget.changed" in db_session.scalars(select(ActivityLog.action)).all()


async def test_the_new_limits_show_up_in_the_summary(
    client: AsyncClient, auth_headers: AuthHeaders
) -> None:
    await client.patch(
        BUDGET_URL, json={"monthly_limit_eur": 8, "daily_limit_eur": 3}, headers=auth_headers()
    )

    body = (await client.get(SUMMARY_URL, headers=auth_headers())).json()

    assert (body["daily_limit_eur"], body["monthly_limit_eur"], body["free_tier_only"]) == (
        3.0,
        8.0,
        False,
    )


async def test_one_limit_can_be_changed_on_its_own(
    client: AsyncClient, auth_headers: AuthHeaders
) -> None:
    await client.patch(
        BUDGET_URL, json={"daily_limit_eur": 1, "monthly_limit_eur": 10}, headers=auth_headers()
    )

    response = await client.patch(
        BUDGET_URL, json={"monthly_limit_eur": 25}, headers=auth_headers()
    )

    assert response.json() == {"daily_limit_eur": 1.0, "monthly_limit_eur": 25.0}


async def test_changing_nothing_records_nothing(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    await client.patch(
        BUDGET_URL, json={"daily_limit_eur": 0, "monthly_limit_eur": 0}, headers=auth_headers()
    )

    assert db_session.scalars(select(BudgetChange)).all() == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"daily_limit_eur": -1},
        {"monthly_limit_eur": "-0.01"},
        {"daily_limit_eur": "abc"},
        {"daily_limit_eur": "0.00001"},  # more than four decimal places
        {"monthly_limit_eur": "99999999999"},  # too many digits
        {"daily_limit_eur": None, "monthly_limit_eur": None},
        {"daily_limit_eur": 1, "other": 1},
        {"daily_limit_eur": 5, "monthly_limit_eur": 1},  # daily above monthly
    ],
)
async def test_invalid_budgets_are_rejected_and_change_nothing(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    db_session: Session,
    payload: dict[str, Any],
) -> None:
    response = await client.patch(BUDGET_URL, json=payload, headers=auth_headers())

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert db_session.scalars(select(BudgetChange)).all() == []


async def test_a_daily_limit_above_the_stored_monthly_limit_is_rejected(
    client: AsyncClient, auth_headers: AuthHeaders
) -> None:
    await client.patch(
        BUDGET_URL, json={"daily_limit_eur": 1, "monthly_limit_eur": 5}, headers=auth_headers()
    )

    response = await client.patch(BUDGET_URL, json={"daily_limit_eur": 6}, headers=auth_headers())

    assert response.status_code == 422
    assert "daily limit" in response.json()["error"]["message"]


async def test_changing_the_budget_needs_a_login(client: AsyncClient) -> None:
    response = await client.patch(BUDGET_URL, json={"daily_limit_eur": 1})

    assert response.status_code == 401


async def test_one_users_budget_change_does_not_touch_another_users(
    client: AsyncClient, auth_headers: AuthHeaders
) -> None:
    await client.patch(
        BUDGET_URL,
        json={"daily_limit_eur": 1, "monthly_limit_eur": 2},
        headers=auth_headers(subject="a"),
    )

    body = (await client.get(SUMMARY_URL, headers=auth_headers(subject="b"))).json()

    assert (body["daily_limit_eur"], body["monthly_limit_eur"]) == (0.0, 0.0)


# --- The dashboard carries a usage snapshot ---------------------------------------------


async def test_the_dashboard_includes_the_ai_usage_snapshot(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    headers = auth_headers()
    user_id = await current_user(client, headers)
    add_usage(db_session, user_id, estimated="0.20", actual="0.10")

    usage = (await client.get("/api/v1/dashboard", headers=headers)).json()["usage"]

    assert usage["spent_today_eur"] == pytest.approx(0.10)
    assert (usage["calls_today"], usage["free_tier_only"]) == (1, True)
    assert set(usage) == {
        "spent_today_eur",
        "spent_month_eur",
        "daily_limit_eur",
        "monthly_limit_eur",
        "calls_today",
        "free_tier_only",
    }
