"""Fetch, filter, score and propose (PRD 4.7). It only ever creates decisions."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from zoneinfo import ZoneInfo

import anyio.to_thread
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.crypto import TokenCipher
from app.core.errors import AppError
from app.core.time import to_user_local, utc_now
from app.llm.errors import BudgetExceeded, LLMError, NoEligibleProvider
from app.llm.router import LLMRouter
from app.llm.types import PromptInput, TaskType
from app.models.decision import DecisionStatus
from app.models.email_item import EmailItem
from app.models.integration_token import IntegrationToken
from app.models.task import TaskPriority
from app.models.user import User
from app.models.user_settings import UserSettings
from app.schemas.decisions import TaskProposal
from app.schemas.email import EmailCategory, EmailTriage, SyncResult
from app.schemas.settings import CareerProfile, EmailFilters
from app.services import activity_service, decision_service, email_rules, gmail_service
from app.services.gmail_client import GmailAuthError, GmailClient, Message
from app.services.notification_service import NotificationKind, NotificationService

MAX_PER_RUN = 50
LIST_LIMIT = 500
SNIPPET_RETENTION = timedelta(days=30)
DECISIONS_NOTICE_INTERVAL = timedelta(hours=3)
RECONNECT_NOTICE_INTERVAL = timedelta(days=1)


@dataclass(frozen=True)
class Preferences:
    profile: CareerProfile
    filters: EmailFilters
    threshold: int


@dataclass(frozen=True)
class Verdict:
    status: str
    category: EmailCategory
    relevance: int
    reasons: list[str]
    proposal: TaskProposal


def _preferences(db: Session, user_id: uuid.UUID) -> Preferences:
    settings = db.scalars(select(UserSettings).where(UserSettings.user_id == user_id)).one()
    return Preferences(
        profile=CareerProfile.model_validate(settings.career_profile),
        filters=EmailFilters.model_validate(settings.email_filters),
        threshold=settings.relevance_threshold,
    )


def _default_proposal(subject: str, category: EmailCategory) -> TaskProposal:
    priority = TaskPriority.HIGH if category == EmailCategory.INTERVIEW else TaskPriority.NORMAL
    return TaskProposal(title=f"Follow up: {subject or '(no subject)'}"[:200], priority=priority)


def _due_date(value: str | None, timezone: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=ZoneInfo(timezone))


def _rules_verdict(message: Message, preferences: Preferences, status: str) -> Verdict:
    score, reasons = email_rules.rule_score(
        sender=message.sender,
        subject=message.subject,
        snippet=message.snippet,
        profile=preferences.profile,
        filters=preferences.filters,
    )
    category = email_rules.rule_category(subject=message.subject, score=score)
    return Verdict(status, category, score, reasons, _default_proposal(message.subject, category))


async def triage(
    llm: LLMRouter, *, user: User, message: Message, preferences: Preferences
) -> Verdict:
    """Only job-alert emails are non-sensitive; nothing else may reach a free tier."""
    try:
        result = await llm.generate(
            TaskType.EMAIL_TRIAGE,
            PromptInput(
                "email_triage",
                {
                    "profile": preferences.profile.model_dump_json(),
                    "sender": message.sender,
                    "subject": message.subject,
                    "received": to_user_local(message.received_at, user.timezone).isoformat(),
                    "snippet": message.snippet,
                },
            ),
            user_id=user.id,
            sensitive=not email_rules.is_job_alert(message.sender, preferences.filters),
            response_schema=EmailTriage,
        )
    except (NoEligibleProvider, BudgetExceeded):
        # Blocked before any call: the email stays unscored and the rules decide.
        return _rules_verdict(message, preferences, "unscored")
    except LLMError:
        return _rules_verdict(message, preferences, "failed")
    answer = result.parsed
    assert isinstance(answer, EmailTriage)  # noqa: S101
    proposal = _default_proposal(message.subject, answer.category)
    suggestion = answer.suggested_task
    if suggestion and suggestion.title.strip():
        proposal = TaskProposal(
            title=suggestion.title.strip()[:200],
            priority=TaskPriority(suggestion.priority),
            due_at=_due_date(suggestion.due_at, user.timezone),
        )
    reasons = [reason[:200] for reason in answer.reasons[:3]]
    return Verdict("scored", answer.category, answer.relevance, reasons, proposal)


def _known_ids(db: Session, user_id: uuid.UUID, ids: list[str]) -> set[str]:
    statement = select(EmailItem.gmail_message_id).where(
        EmailItem.user_id == user_id, EmailItem.gmail_message_id.in_(ids)
    )
    return set(db.scalars(statement))


def _store(
    db: Session, *, user_id: uuid.UUID, message: Message, verdict: Verdict, threshold: int
) -> tuple[bool, bool]:
    """(stored, decision created). Locked, so two syncs cannot store one message twice."""
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(str(user_id)))))
    if _known_ids(db, user_id, [message.id]):
        db.commit()
        return False, False
    decision_id = None
    if verdict.relevance >= threshold:
        decision_id = decision_service.create_decision(
            db,
            user_id=user_id,
            title=verdict.proposal.title,
            rationale="; ".join(verdict.reasons) or "Matched your filters",
            proposal=verdict.proposal,
        ).id
    db.add(
        EmailItem(
            user_id=user_id,
            gmail_message_id=message.id,
            thread_id=message.thread_id,
            sender=message.sender,
            subject=message.subject,
            received_at=message.received_at,
            snippet=message.snippet,
            category=verdict.category,
            relevance=verdict.relevance,
            reasons=verdict.reasons,
            triage_status=verdict.status,
            decision_id=decision_id,
        )
    )
    db.commit()
    return True, decision_id is not None


def clear_old_snippets(db: Session, *, user_id: uuid.UUID, now: datetime) -> None:
    """FR-EMAIL-11: scores and labels stay."""
    db.execute(
        update(EmailItem)
        .where(EmailItem.user_id == user_id, EmailItem.received_at < now - SNIPPET_RETENTION)
        .values(snippet=None)
    )


def is_quiet(db: Session, *, user: User, now: datetime) -> bool:
    settings = db.scalars(select(UserSettings).where(UserSettings.user_id == user.id)).one()
    local = to_user_local(now, user.timezone).time()
    start, end = settings.quiet_start, settings.quiet_end
    if start <= end:
        return start <= local < end
    return local >= start or local < end


def send_notices(
    db: Session,
    notifier: NotificationService,
    *,
    user: User,
    token: IntegrationToken,
    now: datetime,
) -> None:
    """FR-NOTIF-4. Nothing is sent in quiet hours, so a later run sends it (FR-NOTIF-5)."""
    if is_quiet(db, user=user, now=now):
        return
    try:
        if token.status == gmail_service.NEEDS_RECONNECT:
            last = token.reconnect_notified_at
            if last is None or now - last >= RECONNECT_NOTICE_INTERVAL:
                notifier.send(
                    db,
                    user_id=user.id,
                    kind=NotificationKind.INTEGRATION_NEEDS_RECONNECT,
                    title="Reconnect Gmail",
                    body="Jr Sanzy can no longer read your job emails.",
                    url="/settings",
                )
                token.reconnect_notified_at = now
        last = token.decisions_notified_at
        newest = decision_service.list_decisions(
            db, user_id=user.id, status=DecisionStatus.PENDING, limit=1
        )
        is_new = bool(newest) and (last is None or newest[0].created_at > last)
        if is_new and (last is None or now - last >= DECISIONS_NOTICE_INTERVAL):
            count = decision_service.pending_count(db, user_id=user.id)
            notifier.send(
                db,
                user_id=user.id,
                kind=NotificationKind.DECISIONS_PENDING,
                title="Decisions waiting",
                body=f"{count} waiting for your approval.",
                url="/decisions",
            )
            token.decisions_notified_at = now
    except AppError:
        pass  # Push is not set up; the dashboard still shows everything.
    db.commit()


async def sync_user(
    db: Session,
    client: GmailClient,
    cipher: TokenCipher,
    llm: LLMRouter,
    *,
    user: User,
    actor: str = activity_service.ACTOR_USER,
) -> SyncResult:
    """Raises GmailError (GmailAuthError once the connection is marked needs_reconnect)."""
    started = utc_now()
    token = await anyio.to_thread.run_sync(lambda: gmail_service.find_token(db, user_id=user.id))
    if token is None or token.status != gmail_service.CONNECTED:
        raise AppError("GMAIL_NOT_CONNECTED", "Connect Gmail first", status_code=409)
    preferences = await anyio.to_thread.run_sync(_preferences, db, user.id)
    access = await gmail_service.access_token(db, client, cipher, token)
    try:
        ids = await client.list_message_ids(
            access,
            query=email_rules.build_query(preferences.filters, since=token.last_sync_at),
            limit=LIST_LIMIT,
        )
    except GmailAuthError:
        await anyio.to_thread.run_sync(gmail_service.mark_needs_reconnect, db, token)
        raise
    known = await anyio.to_thread.run_sync(_known_ids, db, user.id, ids)
    # Oldest first, so a backlog larger than one run is finished by later runs.
    new_ids = [message_id for message_id in reversed(ids) if message_id not in known]
    result = SyncResult()
    newest: datetime | None = None
    for message_id in new_ids[:MAX_PER_RUN]:
        message = await client.get_message(access, message_id)
        result.fetched += 1
        newest = message.received_at
        if not email_rules.passes_filter(
            sender=message.sender,
            subject=message.subject,
            snippet=message.snippet,
            filters=preferences.filters,
        ):
            continue
        verdict = await triage(llm, user=user, message=message, preferences=preferences)
        stored, proposed = await anyio.to_thread.run_sync(
            partial(
                _store,
                db,
                user_id=user.id,
                message=message,
                verdict=verdict,
                threshold=preferences.threshold,
            )
        )
        result.stored += stored
        result.decisions += proposed

    def finish() -> None:
        has_backlog = len(new_ids) > MAX_PER_RUN
        token.last_sync_at = newest if has_backlog else started - timedelta(minutes=1)
        clear_old_snippets(db, user_id=user.id, now=started)
        activity_service.record(
            db, user_id=user.id, actor=actor, action="email.synced", details=result.model_dump()
        )
        db.commit()

    await anyio.to_thread.run_sync(finish)
    return result


def list_items(
    db: Session,
    *,
    user_id: uuid.UUID,
    category: EmailCategory | None = None,
    min_relevance: int = 0,
    status: str | None = None,
) -> list[EmailItem]:
    statement = select(EmailItem).where(
        EmailItem.user_id == user_id, EmailItem.relevance >= min_relevance
    )
    if category is not None:
        statement = statement.where(EmailItem.category == category)
    if status is not None:
        statement = statement.where(EmailItem.triage_status == status)
    return list(db.scalars(statement.order_by(EmailItem.received_at.desc()).limit(100)))
