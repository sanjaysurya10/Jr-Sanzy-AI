import json
import uuid
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_notification_service
from app.core.config import Settings
from app.main import create_app
from app.models.push_subscription import PushSubscription
from app.services.notification_service import (
    NotificationService,
    PushDeliveryError,
    WebPushChannel,
)
from tests.conftest import AuthHeaders

PUSH_URL = "/api/v1/push"
KEYS = {"p256dh": "B" + "x" * 86, "auth": "a" * 22}


def endpoint(name: str = "one") -> str:
    return f"https://fcm.googleapis.com/fcm/send/{name}"


def subscription_body(name: str = "one", **overrides: Any) -> dict[str, Any]:
    return {"endpoint": endpoint(name), "keys": KEYS, **overrides}


class FakeSender:
    """Stands in for pywebpush. `failures` maps an endpoint to the status it should fail with
    (None means a network error)."""

    def __init__(self) -> None:
        self.failures: dict[str, int | None] = {}
        self.calls: list[tuple[dict[str, Any], str]] = []

    def __call__(self, subscription_info: dict[str, Any], payload: str) -> None:
        self.calls.append((subscription_info, payload))
        failing_endpoint = subscription_info["endpoint"]
        if failing_endpoint in self.failures:
            raise PushDeliveryError(self.failures[failing_endpoint])


@pytest.fixture
def sender(app: FastAPI) -> FakeSender:
    fake_sender = FakeSender()
    service = NotificationService([WebPushChannel(fake_sender, is_configured=True)])
    app.dependency_overrides[get_notification_service] = lambda: service
    return fake_sender


async def subscribe(
    client: AsyncClient, headers: dict[str, str], name: str = "one", **overrides: Any
) -> Any:
    return await client.post(
        f"{PUSH_URL}/subscribe", json=subscription_body(name, **overrides), headers=headers
    )


def stored(db_session: Session, endpoint_url: str) -> PushSubscription | None:
    return db_session.scalars(
        select(PushSubscription).where(PushSubscription.endpoint == endpoint_url)
    ).first()


# --- VAPID public key -------------------------------------------------------------------


async def test_vapid_public_key_is_returned_to_signed_in_users(
    client: AsyncClient, auth_headers: AuthHeaders
) -> None:
    response = await client.get(f"{PUSH_URL}/vapid-public-key", headers=auth_headers())

    assert response.status_code == 200
    assert response.json() == {"public_key": "test-public-key"}


async def test_vapid_public_key_is_not_public(client: AsyncClient) -> None:
    response = await client.get(f"{PUSH_URL}/vapid-public-key")

    assert response.status_code == 401


async def test_push_reports_not_configured_when_vapid_keys_are_missing(
    app: FastAPI, settings: Settings, auth_headers: AuthHeaders
) -> None:
    unconfigured_settings = settings.model_copy(
        update={"vapid_public_key": "", "vapid_private_key": "", "vapid_subject": ""}
    )
    unconfigured_app = create_app(unconfigured_settings)
    unconfigured_app.dependency_overrides.update(app.dependency_overrides)

    async with AsyncClient(
        transport=ASGITransport(app=unconfigured_app), base_url="http://test"
    ) as unconfigured_client:
        key_response = await unconfigured_client.get(
            f"{PUSH_URL}/vapid-public-key", headers=auth_headers()
        )
        test_response = await unconfigured_client.post(f"{PUSH_URL}/test", headers=auth_headers())

    for response in (key_response, test_response):
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "PUSH_NOT_CONFIGURED"


# --- Subscribe --------------------------------------------------------------------------


async def test_subscribe_stores_the_subscription_for_the_caller(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    response = await client.post(
        f"{PUSH_URL}/subscribe",
        json=subscription_body(),
        headers={**auth_headers(), "User-Agent": "TestPhone/1.0"},
    )

    assert response.status_code == 201
    row = stored(db_session, endpoint())
    assert row is not None
    assert str(row.id) == response.json()["id"]
    assert (row.p256dh, row.auth) == (KEYS["p256dh"], KEYS["auth"])
    assert row.user_agent == "TestPhone/1.0"
    assert row.last_success_at is None


async def test_subscribing_twice_updates_instead_of_duplicating(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    first = await subscribe(client, auth_headers())
    new_keys = {"p256dh": "C" + "y" * 86, "auth": "b" * 22}
    second = await subscribe(client, auth_headers(), keys=new_keys)

    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]
    assert db_session.scalar(select(func.count()).select_from(PushSubscription)) == 1
    row = stored(db_session, endpoint())
    assert row is not None
    assert (row.p256dh, row.auth) == (new_keys["p256dh"], new_keys["auth"])


async def test_a_browser_that_switches_accounts_moves_to_the_new_user(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    await subscribe(client, auth_headers(subject="first-user"))
    await subscribe(client, auth_headers(subject="second-user"))

    row = stored(db_session, endpoint())
    assert row is not None
    me = await client.get("/api/v1/me", headers=auth_headers(subject="second-user"))
    assert str(row.user_id) == me.json()["id"]
    assert db_session.scalar(select(func.count()).select_from(PushSubscription)) == 1


async def test_user_agent_is_truncated(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    await client.post(
        f"{PUSH_URL}/subscribe",
        json=subscription_body(),
        headers={**auth_headers(), "User-Agent": "A" * 1000},
    )

    row = stored(db_session, endpoint())
    assert row is not None
    assert row.user_agent is not None
    assert len(row.user_agent) == 300


@pytest.mark.parametrize(
    "overrides",
    [
        {"endpoint": "https://evil.example/push/abc"},
        {"endpoint": "http://fcm.googleapis.com/fcm/send/abc"},
        {"endpoint": "https://127.0.0.1/push"},
        {"endpoint": "https://169.254.169.254/latest/meta-data"},
        {"endpoint": "https://fcm.googleapis.com/" + "x" * 2100},
        {"endpoint": ""},
        {"keys": {"p256dh": "short", "auth": "a" * 22}},
        {"keys": {"p256dh": KEYS["p256dh"], "auth": "a"}},
        {"keys": {"p256dh": "!" * 87, "auth": "a" * 22}},
        {"keys": {"p256dh": KEYS["p256dh"]}},
        {"keys": {**KEYS, "extra": "field"}},
        {"user_id": str(uuid.uuid4())},
    ],
)
async def test_subscribe_rejects_invalid_input(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    db_session: Session,
    overrides: dict[str, Any],
) -> None:
    response = await subscribe(client, auth_headers(), **overrides)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert db_session.scalar(select(func.count()).select_from(PushSubscription)) == 0


# --- Unsubscribe ------------------------------------------------------------------------


async def test_unsubscribe_removes_the_callers_subscription(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    await subscribe(client, auth_headers())

    response = await client.request(
        "DELETE", f"{PUSH_URL}/subscribe", json={"endpoint": endpoint()}, headers=auth_headers()
    )

    assert response.status_code == 204
    assert stored(db_session, endpoint()) is None


async def test_unsubscribing_something_already_gone_is_not_an_error(
    client: AsyncClient, auth_headers: AuthHeaders
) -> None:
    response = await client.request(
        "DELETE",
        f"{PUSH_URL}/subscribe",
        json={"endpoint": endpoint("missing")},
        headers=auth_headers(),
    )

    assert response.status_code == 204


async def test_a_user_cannot_remove_someone_elses_subscription(
    client: AsyncClient, auth_headers: AuthHeaders, db_session: Session
) -> None:
    await subscribe(client, auth_headers(subject="owner"))

    response = await client.request(
        "DELETE",
        f"{PUSH_URL}/subscribe",
        json={"endpoint": endpoint()},
        headers=auth_headers(subject="intruder"),
    )

    assert response.status_code == 204
    assert stored(db_session, endpoint()) is not None


# --- Test notification ------------------------------------------------------------------


async def test_test_notification_with_no_subscriptions_delivers_nothing(
    client: AsyncClient, auth_headers: AuthHeaders, sender: FakeSender
) -> None:
    response = await client.post(f"{PUSH_URL}/test", headers=auth_headers())

    assert response.status_code == 200
    assert response.json() == {"delivered": 0, "failed": 0, "removed": 0}
    assert sender.calls == []


async def test_test_notification_reaches_every_device_of_the_caller(
    client: AsyncClient, auth_headers: AuthHeaders, sender: FakeSender, db_session: Session
) -> None:
    await subscribe(client, auth_headers(), "phone")
    await subscribe(client, auth_headers(), "laptop")

    response = await client.post(f"{PUSH_URL}/test", headers=auth_headers())

    assert response.json() == {"delivered": 2, "failed": 0, "removed": 0}
    assert {info["endpoint"] for info, _ in sender.calls} == {endpoint("phone"), endpoint("laptop")}
    info, payload = sender.calls[0]
    assert info["keys"] == KEYS
    assert json.loads(payload) == {
        "kind": "test",
        "title": "Jr Sanzy",
        "body": "Test notification: push is working.",
        "url": "/settings",
    }
    for name in ("phone", "laptop"):
        row = stored(db_session, endpoint(name))
        assert row is not None
        assert row.last_success_at is not None


async def test_test_notification_never_reaches_other_users_devices(
    client: AsyncClient, auth_headers: AuthHeaders, sender: FakeSender
) -> None:
    await subscribe(client, auth_headers(subject="other"), "theirs")
    await subscribe(client, auth_headers(subject="me"), "mine")

    await client.post(f"{PUSH_URL}/test", headers=auth_headers(subject="me"))

    assert [info["endpoint"] for info, _ in sender.calls] == [endpoint("mine")]


@pytest.mark.parametrize("gone_status", [404, 410])
async def test_subscriptions_the_push_service_reports_gone_are_deleted(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    sender: FakeSender,
    db_session: Session,
    gone_status: int,
) -> None:
    await subscribe(client, auth_headers(), "stale")
    await subscribe(client, auth_headers(), "fresh")
    sender.failures[endpoint("stale")] = gone_status

    response = await client.post(f"{PUSH_URL}/test", headers=auth_headers())

    assert response.json() == {"delivered": 1, "failed": 0, "removed": 1}
    assert stored(db_session, endpoint("stale")) is None
    assert stored(db_session, endpoint("fresh")) is not None


@pytest.mark.parametrize("failure", [500, 503, 429, 400, 401, 403, None])
async def test_other_failures_are_counted_but_keep_the_subscription(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    sender: FakeSender,
    db_session: Session,
    failure: int | None,
) -> None:
    await subscribe(client, auth_headers(), "flaky")
    sender.failures[endpoint("flaky")] = failure

    response = await client.post(f"{PUSH_URL}/test", headers=auth_headers())

    assert response.json() == {"delivered": 0, "failed": 1, "removed": 0}
    row = stored(db_session, endpoint("flaky"))
    assert row is not None
    assert row.last_success_at is None


async def test_one_failing_device_does_not_stop_the_others(
    client: AsyncClient, auth_headers: AuthHeaders, sender: FakeSender
) -> None:
    for name in ("a", "b", "c"):
        await subscribe(client, auth_headers(), name)
    sender.failures[endpoint("a")] = 500
    sender.failures[endpoint("b")] = 410

    response = await client.post(f"{PUSH_URL}/test", headers=auth_headers())

    assert response.json() == {"delivered": 1, "failed": 1, "removed": 1}
    assert len(sender.calls) == 3
