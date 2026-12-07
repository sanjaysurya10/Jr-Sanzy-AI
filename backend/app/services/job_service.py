"""Scheduled jobs (PRD 4.13). Each is safe to repeat and leaves a job_runs row."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import TokenCipher
from app.core.time import utc_now
from app.llm.router import LLMRouter
from app.models.integration_token import IntegrationToken
from app.models.job_run import JobRun
from app.models.user import User
from app.services import decision_service, email_sync_service, gmail_service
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
