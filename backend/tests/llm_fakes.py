"""A scripted stand-in for a model provider (FR-LLM-9). Tests never call a real API."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.llm.types import ProviderResponse


@dataclass(frozen=True)
class Reply:
    text: str = "ok"
    input_tokens: int = 100
    output_tokens: int = 50
    latency_ms: int = 7


@dataclass(frozen=True)
class Hang:
    """Never finishes in time, so the router's timeout fires."""

    seconds: float = 5.0


@dataclass(frozen=True)
class CallRecord:
    model: str
    prompt: str
    images: Sequence[bytes] | None
    max_output_tokens: int
    timeout_seconds: float
    json_output: bool


class FakeProvider:
    """Plays back a script: a Reply returns text, an Exception is raised, a Hang times out.
    When the script runs out it keeps returning the last item."""

    def __init__(
        self,
        name: str = "fake",
        *,
        is_free_tier: bool = True,
        supports_vision: bool = True,
        estimate: str | Decimal = "0",
        actual: str | Decimal = "0",
        script: Sequence[Reply | Exception | Hang] = (Reply(),),
    ) -> None:
        self._name = name
        self._is_free_tier = is_free_tier
        self._supports_vision = supports_vision
        self._estimate = Decimal(estimate)
        self._actual = Decimal(actual)
        self._script = list(script)
        self.calls: list[CallRecord] = []

    @property
    def name(self) -> str:
        return self._name

    @property
    def is_free_tier(self) -> bool:
        return self._is_free_tier

    @property
    def supports_vision(self) -> bool:
        return self._supports_vision

    def estimate_cost(
        self, model: str, prompt: str, images: Sequence[bytes] | None, max_output_tokens: int
    ) -> Decimal:
        return self._estimate

    def actual_cost(self, model: str, input_tokens: int, output_tokens: int) -> Decimal:
        return self._actual

    async def call(
        self,
        *,
        model: str,
        prompt: str,
        images: Sequence[bytes] | None,
        max_output_tokens: int,
        timeout_seconds: float,
        json_output: bool,
    ) -> ProviderResponse:
        self.calls.append(
            CallRecord(model, prompt, images, max_output_tokens, timeout_seconds, json_output)
        )
        index = min(len(self.calls), len(self._script)) - 1
        step = self._script[index]
        if isinstance(step, Exception):
            raise step
        if isinstance(step, Hang):
            await asyncio.sleep(step.seconds)
        reply = step if isinstance(step, Reply) else Reply()
        return ProviderResponse(
            text=reply.text,
            input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens,
            latency_ms=reply.latency_ms,
        )
