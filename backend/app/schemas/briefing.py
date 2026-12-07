from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BriefingOutput(BaseModel):
    """What the model returns (FR-BRIEF-3)."""

    headline: str = Field(min_length=1)
    bullets: list[str] = []
    full_text: str = ""


class BriefingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    local_date: date
    headline: str
    bullets: list[str]
    full_text: str
    source: Literal["ai", "fallback"]
    version: int
    created_at: datetime


class BriefingToday(BaseModel):
    briefing: BriefingRead | None


class BriefingList(BaseModel):
    items: list[BriefingRead]
