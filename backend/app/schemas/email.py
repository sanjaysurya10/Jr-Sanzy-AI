import uuid
from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EmailCategory(StrEnum):
    JOB_OPPORTUNITY = "job_opportunity"
    INTERVIEW = "interview"
    DEADLINE = "deadline"
    OTHER = "other"


class SuggestedTask(BaseModel):
    title: str
    priority: Literal["critical", "high", "normal", "low"] = "normal"
    due_at: str | None = None


class EmailTriage(BaseModel):
    """What the model returns for one email (FR-EMAIL-6)."""

    category: EmailCategory
    relevance: int = Field(ge=0, le=100)
    reasons: list[str] = []
    suggested_task: SuggestedTask | None = None


class EmailItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sender: str
    subject: str
    received_at: datetime
    snippet: str | None
    category: EmailCategory
    relevance: int
    reasons: list[str]
    triage_status: Literal["unscored", "scored", "failed"]
    user_label: Literal["approved", "rejected"] | None
    decision_id: uuid.UUID | None


class EmailItemList(BaseModel):
    items: list[EmailItemRead]


class SyncResult(BaseModel):
    fetched: int = 0
    stored: int = 0
    decisions: int = 0


class GmailStatus(BaseModel):
    status: Literal["not_configured", "disconnected", "connected", "needs_reconnect"]
    last_sync_at: datetime | None = None


class GmailConnect(BaseModel):
    url: str
