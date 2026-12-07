"""What is deleted, and when (PRD 5.3)."""

from datetime import datetime, timedelta

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.models.activity_log import ActivityLog
from app.models.assistant_message import AssistantMessage
from app.models.email_item import EmailItem
from app.models.idempotency_key import IdempotencyKey
from app.models.llm_usage import LlmUsage

RAW_TEXT_AGE = timedelta(days=30)
LOG_AGE = timedelta(days=365)
IDEMPOTENCY_AGE = timedelta(hours=24)


def clean_up(db: Session, *, now: datetime) -> dict[str, int]:
    snippets = db.scalars(
        update(EmailItem)
        .where(EmailItem.received_at < now - RAW_TEXT_AGE, EmailItem.snippet.is_not(None))
        .values(snippet=None)
        .returning(EmailItem.id)
    ).all()
    # Voice transcripts and replies follow the email snippet rule (FR-VOICE-8).
    messages = db.scalars(
        delete(AssistantMessage)
        .where(AssistantMessage.created_at < now - RAW_TEXT_AGE)
        .returning(AssistantMessage.id)
    ).all()
    keys = db.scalars(
        delete(IdempotencyKey)
        .where(IdempotencyKey.created_at < now - IDEMPOTENCY_AGE)
        .returning(IdempotencyKey.id)
    ).all()
    usage = db.scalars(
        delete(LlmUsage).where(LlmUsage.created_at < now - LOG_AGE).returning(LlmUsage.id)
    ).all()
    activity = db.scalars(
        delete(ActivityLog).where(ActivityLog.created_at < now - LOG_AGE).returning(ActivityLog.id)
    ).all()
    return {
        "snippets": len(snippets),
        "messages": len(messages),
        "idempotency_keys": len(keys),
        "llm_usage": len(usage),
        "activity": len(activity),
    }
