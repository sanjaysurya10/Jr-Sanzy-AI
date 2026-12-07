"""Gmail triage and decisions against a pretend Google and a fake model. Nothing is real."""

import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_gmail_client, get_llm_router, get_token_cipher
from app.core.config import Settings
from app.core.crypto import TokenCipher
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.llm.budget import BudgetController
from app.llm.errors import PermanentProviderError
from app.llm.prompt_library import PromptLibrary
from app.llm.router import LLMRouter
from app.llm.types import ProviderChoice, TaskConfig, TaskType
from app.models.activity_log import ActivityLog
from app.models.decision import Decision, DecisionStatus
from app.models.email_item import EmailItem
from app.models.integration_token import IntegrationToken
from app.models.task import Task, TaskSource
from app.models.user import User
from app.models.user_settings import UserSettings
from app.schemas.decisions import TaskProposal
from app.schemas.settings import CareerProfile, EmailFilters
from app.services import (
    decision_service,
    email_rules,
    email_sync_service,
    gmail_service,
    job_service,
)
from app.services.gmail_client import SCOPE, GmailAuthError, GmailClient, GmailError
from app.services.notification_service import NotificationService, SendResult
from tests.conftest import AuthHeaders
from tests.llm_fakes import FakeProvider, Reply

ALERT = "alerts@jobs.example"
CIPHER = TokenCipher(Fernet.generate_key().decode())
ANSWER = json.dumps(
    {
        "category": "job_opportunity",
        "relevance": 90,
        "reasons": ["Python role"],
        "suggested_task": {"title": "Apply to Acme", "priority": "high", "due_at": "2030-01-05"},
    }
)
MAIL = {
    "m1": (f"Job Alerts <{ALERT}>", "New Python developer job", "Dublin &amp; remote"),
    "m2": ("Pat <pat@acme.example>", "Interview for Python developer", "Can you do Tuesday?"),
    "m3": ("Shop <news@shop.example>", "Big sale", "Half price shoes"),
}


class Google:
    """Answers the OAuth and Gmail calls from MAIL."""

    def __init__(self) -> None:
        self.refresh_error = False
        self.api_status = 200
        self.revoked = 0
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path.endswith("/revoke"):
            self.revoked += 1
            return httpx.Response(200)
        if path.endswith("/token"):
            if self.refresh_error:
                return httpx.Response(400, json={"error": "invalid_grant"})
            return httpx.Response(
                200,
                json={
                    "access_token": "access",
                    "refresh_token": "refresh",
                    "expires_in": 3600,
                    "scope": SCOPE,
                },
            )
        if self.api_status != 200:
            return httpx.Response(self.api_status)
        if path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": key} for key in reversed(MAIL)]})
        message_id = path.rsplit("/", 1)[1]
        sender, subject, snippet = MAIL[message_id]
        headers = [{"name": "From", "value": sender}, {"name": "Subject", "value": subject}]
        return httpx.Response(
            200,
            json={
                "id": message_id,
                "internalDate": str(int(datetime.now(UTC).timestamp() * 1000)),
                "snippet": snippet,
                "payload": {"headers": headers},
            },
        )


def client_for(google: Callable[[httpx.Request], httpx.Response]) -> GmailClient:
    return GmailClient(
        client_id="id",
        client_secret="secret",  # noqa: S106
        redirect_uri="https://api.example.test/callback",
        transport=httpx.MockTransport(google),
    )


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
        tasks={TaskType.EMAIL_TRIAGE: config},
        retry_delay_seconds=0,
    )


class Notices(NotificationService):
    def __init__(self) -> None:
        super().__init__([])
        self.sent: list[str] = []

    def send(self, db: Session, **message: Any) -> SendResult:
        self.sent.append(message["kind"].value)
        return SendResult(delivered=1)


def settings_of(db: Session, user: User) -> UserSettings:
    return db.scalars(select(UserSettings).where(UserSettings.user_id == user.id)).one()


def set_up(db: Session, user: User) -> None:
    settings = settings_of(db, user)
    settings.email_filters = {"job_alert_senders": [ALERT]}
    settings.career_profile = {"target_roles": ["Python developer"], "skills": ["Python"]}
    settings.relevance_threshold = 60
    settings.quiet_start = settings.quiet_end = time(0)
    db.flush()


async def connect(db: Session, google: Google, user: User) -> None:
    await gmail_service.complete_connection(
        db, client_for(google), CIPHER, user_id=user.id, code="code"
    )


async def sync(
    db: Session, factory: sessionmaker[Session], google: Google, user: User, provider: FakeProvider
) -> Any:
    return await email_sync_service.sync_user(
        db, client_for(google), CIPHER, router_for(factory, provider), user=user
    )


def items(db: Session) -> dict[str, EmailItem]:
    return {item.gmail_message_id: item for item in db.scalars(select(EmailItem))}


def test_filtering_query_and_rule_score() -> None:
    filters = EmailFilters(
        allowed_senders=["acme.example"], blocked_senders=["spam@acme.example"], keywords=["role"]
    )
    passes = email_rules.passes_filter
    assert passes(sender="a@hr.acme.example", subject="hi", snippet="", filters=filters)
    assert passes(sender="x@y.example", subject="A role", snippet="", filters=filters)
    assert not passes(sender="spam@acme.example", subject="role", snippet="", filters=filters)
    assert not passes(sender="x@y.example", subject="payroll", snippet="", filters=filters)
    assert not email_rules.is_job_alert("x@jobs.example", EmailFilters())
    query = email_rules.build_query(filters, since=datetime(2030, 1, 1, tzinfo=UTC))
    assert query.startswith('{from:acme.example "role"} after:')
    assert email_rules.build_query(EmailFilters(), since=None).endswith("newer_than:7d")

    profile = CareerProfile(
        target_roles=["Developer"], skills=["Python", "SQL", "AWS"], avoid_keywords=["unpaid"]
    )
    alerts = EmailFilters(job_alert_senders=[ALERT])

    def score(sender: str, subject: str) -> int:
        return email_rules.rule_score(
            sender=sender, subject=subject, snippet="", profile=profile, filters=alerts
        )[0]

    assert score("x@y.example", "Developer: Python SQL AWS") == 80
    assert score(ALERT, "Developer: Python SQL AWS") == 100
    assert score(ALERT, "Unpaid developer") == 0
    assert email_rules.rule_category(subject="Interview", score=0) == "interview"
    assert email_rules.rule_category(subject="Closing date soon", score=0) == "deadline"
    assert email_rules.rule_category(subject="Hello", score=0) == "other"


async def test_with_no_budget_only_job_alerts_reach_the_free_tier(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    set_up(db_session, user)
    google = Google()
    await connect(db_session, google, user)
    provider = FakeProvider("fake", is_free_tier=True, script=[Reply(ANSWER)])

    result = await sync(db_session, session_factory, google, user, provider)

    assert (result.fetched, result.stored, result.decisions) == (3, 2, 2)
    [call] = provider.calls
    assert ALERT in call.prompt
    assert "pat@acme.example" not in call.prompt
    stored = items(db_session)
    assert (stored["m1"].triage_status, stored["m2"].triage_status) == ("scored", "unscored")
    assert stored["m1"].snippet == "Dublin & remote"
    assert (stored["m2"].category, stored["m2"].relevance) == ("interview", 60)
    assert "m3" not in stored
    # The body is never asked for, and nothing is ever changed in Gmail.
    reads = [r for r in google.requests if r.url.host == "gmail.googleapis.com"]
    assert all(r.method == "GET" for r in reads)
    assert all(r.url.params.get("format", "metadata") == "metadata" for r in reads)
    again = await sync(db_session, session_factory, google, user, provider)
    assert (again.stored, len(provider.calls)) == (0, 1)
    logged = json.dumps([entry.details for entry in db_session.scalars(select(ActivityLog))])
    assert "Python" not in logged


async def test_model_failure_falls_back_to_rules(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    set_up(db_session, user)
    google = Google()
    await connect(db_session, google, user)
    provider = FakeProvider("fake", script=[PermanentProviderError("HTTP_400")])

    await sync(db_session, session_factory, google, user, provider)

    assert items(db_session)["m1"].triage_status == "failed"


async def test_approve_edit_reject_and_expire(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    set_up(db_session, user)
    google = Google()
    await connect(db_session, google, user)
    provider = FakeProvider("fake", script=[Reply(ANSWER)])
    await sync(db_session, session_factory, google, user, provider)
    stored = items(db_session)
    first, second = stored["m1"].decision_id, stored["m2"].decision_id
    assert first is not None and second is not None
    assert db_session.scalars(select(Task)).all() == []  # Nothing happens before approval.

    edited = TaskProposal(title="Apply tonight")
    for _ in range(2):
        decision_service.approve(db_session, user_id=user.id, decision_id=first, edited=edited)
    decision_service.reject(db_session, user_id=user.id, decision_id=second, reason="no")
    decision_service.reject(db_session, user_id=user.id, decision_id=second)

    [task] = db_session.scalars(select(Task)).all()
    assert (task.title, task.source, task.source_ref) == ("Apply tonight", TaskSource.EMAIL, first)
    db_session.expire_all()
    assert (items(db_session)["m1"].user_label, items(db_session)["m2"].user_label) == (
        "approved",
        "rejected",
    )
    with pytest.raises(AppError) as closed:
        decision_service.approve(db_session, user_id=user.id, decision_id=second)
    assert closed.value.status_code == 409

    old = decision_service.create_decision(
        db_session, user_id=user.id, title="Old", rationale="r", proposal=edited
    )
    old.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.flush()
    assert decision_service.pending_count(db_session, user_id=user.id) == 0
    assert job_service.expire_decisions(db_session).counts == {"expired": 1}
    assert db_session.get_one(Decision, old.id).status == DecisionStatus.EXPIRED


async def test_expired_grant_marks_reconnect_and_notifies_once(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    set_up(db_session, user)
    google = Google()
    await connect(db_session, google, user)
    token = db_session.scalars(select(IntegrationToken)).one()
    assert "access" not in token.access_token_enc
    token.expires_at = datetime.now(UTC)
    google.refresh_error = True
    notices = Notices()
    router = router_for(session_factory, FakeProvider("fake"))

    for _ in range(2):
        await job_service.sync_email(db_session, client_for(google), CIPHER, router, notices)

    assert token.status == gmail_service.NEEDS_RECONNECT
    assert notices.sent == ["integration_needs_reconnect"]
    with pytest.raises(AppError):
        await sync(db_session, session_factory, google, user, FakeProvider("fake"))


async def test_job_syncs_notifies_and_records_failures(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    set_up(db_session, user)
    google = Google()
    await connect(db_session, google, user)
    notices = Notices()
    router = router_for(session_factory, FakeProvider("fake", script=[Reply(ANSWER)]))

    run = await job_service.sync_email(db_session, client_for(google), CIPHER, router, notices)
    await job_service.sync_email(db_session, client_for(google), CIPHER, router, notices)
    google.api_status = 500
    broken = await job_service.sync_email(db_session, client_for(google), CIPHER, router, notices)

    assert (run.status, run.counts["decisions"]) == ("ok", 2)
    assert (broken.status, broken.error) == ("error", "GmailError")
    assert notices.sent == ["decisions_pending"]


async def test_quiet_hours_hold_notifications(db_session: Session, user: User) -> None:
    settings = settings_of(db_session, user)
    settings.quiet_start, settings.quiet_end = time(23), time(7)

    def quiet(hour: int) -> bool:
        now = datetime(2030, 1, 1, hour, tzinfo=UTC)
        return email_sync_service.is_quiet(db_session, user=user, now=now)

    assert (quiet(23), quiet(3), quiet(12)) == (True, True, False)


async def test_old_snippets_are_cleared(
    db_session: Session, session_factory: sessionmaker[Session], user: User
) -> None:
    set_up(db_session, user)
    google = Google()
    await connect(db_session, google, user)
    await sync(db_session, session_factory, google, user, FakeProvider("fake"))

    email_sync_service.clear_old_snippets(
        db_session, user_id=user.id, now=datetime.now(UTC) + timedelta(days=31)
    )

    db_session.expire_all()
    assert {item.snippet for item in items(db_session).values()} == {None}


def test_request_urls_are_not_logged() -> None:
    configure_logging()

    assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)


async def test_client_errors_and_state() -> None:
    with pytest.raises(GmailAuthError):
        await client_for(lambda _: httpx.Response(401)).list_message_ids("a", query="q", limit=1)
    with pytest.raises(GmailError):
        await client_for(lambda _: httpx.Response(500)).exchange_code("c")

    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(GmailError):
        await client_for(unreachable).revoke("t")
    with pytest.raises(AppError):
        gmail_service.read_state(CIPHER, "forged")


async def test_endpoints_from_connect_to_disconnect(
    app: FastAPI,
    client: AsyncClient,
    session_factory: sessionmaker[Session],
    auth_headers: AuthHeaders,
    settings: Settings,
) -> None:
    google = Google()
    app.dependency_overrides[get_gmail_client] = lambda: client_for(google)
    app.dependency_overrides[get_token_cipher] = lambda: CIPHER
    router = router_for(session_factory, FakeProvider("fake", script=[Reply(ANSWER)]))
    app.dependency_overrides[get_llm_router] = lambda: router
    settings.job_secret = "job-secret"  # noqa: S105
    headers = auth_headers()
    api = "/api/v1"

    before = await client.get(f"{api}/integrations/gmail", headers=headers)
    saved = await client.patch(
        f"{api}/settings",
        json={
            "email_filters": {"job_alert_senders": [ALERT]},
            "career_profile": {"target_roles": ["Python developer"], "skills": ["Python"]},
            "relevance_threshold": 60,
        },
        headers=headers,
    )
    link = await client.get(f"{api}/integrations/gmail/connect", headers=headers)
    state = parse_qs(urlparse(link.json()["url"]).query)["state"][0]
    forged = await client.get(f"{api}/integrations/gmail/callback?state=x&code=c")
    returned = await client.get(
        f"{api}/integrations/gmail/callback", params={"state": state, "code": "c"}
    )
    synced = await client.post(f"{api}/email/sync", headers=headers)
    inbox = await client.get(f"{api}/email/items?min_relevance=80", headers=headers)
    listed = await client.get(f"{api}/decisions?status=pending", headers=headers)
    dashboard = await client.get(f"{api}/dashboard", headers=headers)
    first, second = (item["id"] for item in listed.json()["items"])
    approved = await client.post(f"{api}/decisions/{first}/approve", json={}, headers=headers)
    rejected = await client.post(f"{api}/decisions/{second}/reject", json={}, headers=headers)
    no_secret = await client.post(f"{api}/jobs/email-sync")
    job = await client.post(f"{api}/jobs/email-sync", headers={"X-Job-Secret": "job-secret"})
    expire = await client.post(
        f"{api}/jobs/decisions-expire", headers={"X-Job-Secret": "job-secret"}
    )
    removed = await client.delete(f"{api}/integrations/gmail", headers=headers)
    after = await client.get(f"{api}/integrations/gmail", headers=headers)

    assert before.json()["status"] == "not_configured"
    assert saved.json()["relevance_threshold"] == 60
    assert forged.headers["location"].endswith("gmail=failed")
    assert returned.headers["location"].endswith("/settings?gmail=connected")
    assert synced.json()["stored"] == 2
    assert [item["relevance"] for item in inbox.json()["items"]] == [90]
    assert listed.json()["pending_count"] == 2
    assert dashboard.json()["pending_decision_count"] == 2
    assert (approved.json()["status"], rejected.json()["status"]) == ("approved", "rejected")
    assert (no_secret.status_code, job.json()["status"], expire.status_code) == (401, "ok", 200)
    assert (removed.status_code, google.revoked) == (204, 1)
    assert after.json()["last_sync_at"] is None


async def test_gmail_is_off_until_configured(
    client: AsyncClient, auth_headers: AuthHeaders
) -> None:
    response = await client.get("/api/v1/integrations/gmail/connect", headers=auth_headers())

    assert response.json()["error"]["code"] == "GMAIL_NOT_CONFIGURED"
