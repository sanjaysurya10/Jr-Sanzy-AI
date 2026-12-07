import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel


class TaskType(StrEnum):
    FOOD_ESTIMATE = "food_estimate"
    EMAIL_TRIAGE = "email_triage"
    BRIEFING = "briefing"
    VOICE_INTENT = "voice_intent"


@dataclass(frozen=True)
class PromptInput:
    """Which prompt file to use and the values for its placeholders (FR-LLM-8)."""

    template: str
    variables: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderResponse:
    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


@dataclass(frozen=True)
class ProviderChoice:
    provider: str
    model: str


@dataclass(frozen=True)
class TaskConfig:
    chain: tuple[ProviderChoice, ...]
    max_output_tokens: int
    timeout_seconds: float
    needs_vision: bool


@dataclass(frozen=True)
class LLMResult:
    text: str
    parsed: BaseModel | None
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    estimated_cost_eur: Decimal
    actual_cost_eur: Decimal
    latency_ms: int
    usage_id: uuid.UUID
