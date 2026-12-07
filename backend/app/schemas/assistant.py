import uuid
from datetime import date, datetime, time
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.assistant_message import MessageChannel
from app.models.task import TaskPriority

CommandText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Intent(StrEnum):
    ADD_TASK = "add_task"
    COMPLETE_TASK = "complete_task"
    LIST_TODAY = "list_today"
    LOG_FOOD_TEXT = "log_food_text"
    GET_BRIEFING = "get_briefing"
    GENERATE_BRIEFING = "generate_briefing"
    UNKNOWN = "unknown"


class VoiceIntent(BaseModel):
    intent: Intent
    confidence: float = Field(ge=0, le=1)
    title: str | None = None
    priority: TaskPriority | None = None
    due_date: date | None = None
    due_time: time | None = None


class AssistantMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: CommandText
    channel: MessageChannel = MessageChannel.TEXT


class AssistantReply(BaseModel):
    reply_text: str
    reply_detail: str | None
    intent: Intent | None
    action_id: uuid.UUID | None


class UndoResult(BaseModel):
    reply_text: str


class AssistantMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    text: str
    channel: MessageChannel
    intent: Intent | None
    reply_text: str | None
    reply_detail: str | None
    action_id: uuid.UUID | None
    undone_at: datetime | None
    created_at: datetime


class AssistantMessageList(BaseModel):
    items: list[AssistantMessageRead]
    next_cursor: str | None
