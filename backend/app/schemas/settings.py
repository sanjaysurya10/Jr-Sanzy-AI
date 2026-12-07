from datetime import time
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Term = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Terms = Annotated[list[Term], Field(max_length=30)]


class CareerProfile(BaseModel):
    """What a relevant job looks like (FR-SET-3)."""

    model_config = ConfigDict(extra="forbid")

    target_roles: Terms = []
    skills: Terms = []
    locations: Terms = []
    seniority: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    avoid_keywords: Terms = []


class EmailFilters(BaseModel):
    """Which emails are looked at (FR-SET-4)."""

    model_config = ConfigDict(extra="forbid")

    allowed_senders: Terms = []
    blocked_senders: Terms = []
    job_alert_senders: Terms = []
    keywords: Terms = []


class SettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    calorie_target: int | None
    protein_target_g: int | None
    career_profile: CareerProfile
    email_filters: EmailFilters
    relevance_threshold: int
    earliest_wake_time: time
    min_sleep_hours: float
    briefing_fallback_time: time
    quiet_start: time
    quiet_end: time
    laptop_greeting_enabled: bool


class SettingsUpdate(BaseModel):
    """Only the fields sent are changed; null clears a nutrition target."""

    model_config = ConfigDict(extra="forbid")

    calorie_target: Annotated[int, Field(ge=500, le=10000)] | None = None
    protein_target_g: Annotated[int, Field(ge=10, le=500)] | None = None
    career_profile: CareerProfile | None = None
    email_filters: EmailFilters | None = None
    relevance_threshold: Annotated[int, Field(ge=0, le=100)] | None = None
    earliest_wake_time: time | None = None
    min_sleep_hours: Annotated[float, Field(ge=0, le=12)] | None = None
    briefing_fallback_time: time | None = None
    quiet_start: time | None = None
    quiet_end: time | None = None
    laptop_greeting_enabled: bool | None = None
