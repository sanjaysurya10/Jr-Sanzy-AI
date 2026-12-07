import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints

from app.models.decision import DecisionStatus
from app.models.task import TaskPriority
from app.schemas.tasks import TaskTitle


class TaskProposal(BaseModel):
    """The payload of an add_task_from_email decision."""

    model_config = ConfigDict(extra="forbid")

    title: TaskTitle
    priority: TaskPriority = TaskPriority.NORMAL
    due_at: AwareDatetime | None = None


class DecisionApprove(BaseModel):
    """`payload` replaces the proposal when the user edited it (FR-DEC-3)."""

    model_config = ConfigDict(extra="forbid")

    payload: TaskProposal | None = None


class DecisionReject(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class DecisionRead(BaseModel):
    id: uuid.UUID
    type: str
    title: str
    rationale: str
    payload: TaskProposal
    source: str
    status: DecisionStatus
    expires_at: datetime
    decided_at: datetime | None
    created_at: datetime


class DecisionList(BaseModel):
    items: list[DecisionRead]
    pending_count: int
