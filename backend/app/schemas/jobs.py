from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class JobResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: str
    counts: dict[str, Any]


class JobRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_name: str
    status: str
    started_at: datetime
    counts: dict[str, Any]


class JobRunList(BaseModel):
    items: list[JobRunRead]
