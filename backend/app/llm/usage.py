"""Writing llm_usage rows (FR-LLM-7)."""

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.llm_usage import LlmUsage

STATUS_OK = "ok"
STATUS_ERROR = "error"
STATUS_BLOCKED = "blocked"


@dataclass(frozen=True)
class AttemptRecord:
    """Everything stored about one attempt. Numbers and codes only: never prompt text, replies
    or images."""

    user_id: uuid.UUID
    task: str
    provider: str
    model: str
    status: str
    sensitive: bool
    attempt: int
    estimated_cost: Decimal
    actual_cost: Decimal | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int | None = None
    error_code: str | None = None


def record_attempt(db: Session, record: AttemptRecord) -> LlmUsage:
    row = LlmUsage(
        user_id=record.user_id,
        task=record.task,
        provider=record.provider,
        model=record.model,
        status=record.status,
        sensitive=record.sensitive,
        attempt=record.attempt,
        estimated_cost_eur=record.estimated_cost,
        actual_cost_eur=record.actual_cost,
        input_tokens=record.input_tokens,
        output_tokens=record.output_tokens,
        latency_ms=record.latency_ms,
        error_code=record.error_code,
    )
    db.add(row)
    db.flush()
    return row
