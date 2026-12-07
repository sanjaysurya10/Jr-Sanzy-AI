"""Scheduled jobs (PRD 4.13). Each is safe to repeat and leaves a job_runs row."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import TokenCipher
from app.core.time import to_user_local, utc_now
from app.llm.router import LLMRouter
from app.models.integration_token import IntegrationToken
from app.models.job_run import JobRun
from app.models.user import User
from app.models.user_settings import UserSettings
from app.services import (
    briefing_service,
    decision_service,
    email_sync_service,
    gmail_service,
    retention_service,
)
from app.services.gmail_client import GmailClient, GmailError
from app.services.notification_service import NotificationService


def _record(
    db: Session, *, name: str, started: datetime, counts: dict[str, int], error: str | None
) -> JobRun:
    run = JobRun(
        job_name=name,
        started_at=started,
        finished_at=utc_now(),
        status="error" if error else "ok",
        counts=counts,
        error=error,
    )
    db.add(run)
    db.commit()
    return run


def expire_decisions(db: Session) -> JobRun:
    started = utc_now()
    count = decision_service.expire_due(db, now=started)
    return _record(
        db, name="decisions-expire", started=started, counts={"expired": count}, error=None
    )


async def sync_email(
    db: Session,
    client: GmailClient,
    cipher: TokenCipher,
    llm: LLMRouter,
    notifier: NotificationService,
) -> JobRun:
    started = utc_now()
    counts = {"users": 0, "fetched": 0, "stored": 0, "decisions": 0, "failed": 0}
    error: str | None = None
    user_ids = list(
        db.scalars(
            select(IntegrationToken.user_id).where(
                IntegrationToken.provider == gmail_service.PROVIDER
            )
        )
    )
    for user_id in user_ids:
        user = db.get_one(User, user_id)
        token = gmail_service.find_token(db, user_id=user_id)
        if token is None:
            continue
        counts["users"] += 1
        if token.status == gmail_service.CONNECTED:
            try:
                result = await email_sync_service.sync_user(
                    db, client, cipher, llm, user=user, actor="job:email-sync"
                )
                counts["fetched"] += result.fetched
                counts["stored"] += result.stored
                counts["decisions"] += result.decisions
            except GmailError as failure:
                # The class name only: messages could carry account details.
                db.rollback()
                counts["failed"] += 1
                error = type(failure).__name__
        email_sync_service.send_notices(db, notifier, user=user, token=token, now=utc_now())
    return _record(db, name="email-sync", started=started, counts=counts, error=error)


def clean_up(db: Session) -> JobRun:
    started = utc_now()
    counts = retention_service.clean_up(db, now=started)
    return _record(db, name="retention-cleanup", started=started, counts=counts, error=None)


async def briefing_fallback(
    db: Session, llm: LLMRouter, notifier: NotificationService, *, now: datetime | None = None
) -> JobRun:
    """For everyone whose fallback time has passed and who has no briefing today."""
    started = now or utc_now()
    counts = {"generated": 0}
    rows = db.execute(
        select(User, UserSettings.briefing_fallback_time).join(
            UserSettings, UserSettings.user_id == User.id
        )
    ).all()
    for user, fallback_time in rows:
        local = to_user_local(started, user.timezone)
        if local.time() < fallback_time:
            continue
        if briefing_service.current(db, user_id=user.id, day=local.date()) is not None:
            continue
        await briefing_service.generate(db, llm, notifier, user=user, trigger="fallback_job")
        counts["generated"] += 1
    return _record(db, name="briefing-fallback", started=started, counts=counts, error=None)


def latest_runs(db: Session) -> list[JobRun]:
    """The last run of each job (FR-JOB-4). Counts only, never anyone's data."""
    statement = (
        select(JobRun).distinct(JobRun.job_name).order_by(JobRun.job_name, JobRun.started_at.desc())
    )
    return list(db.scalars(statement))
