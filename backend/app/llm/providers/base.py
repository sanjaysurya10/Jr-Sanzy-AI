from collections.abc import Sequence
from decimal import Decimal
from typing import Protocol

from app.llm.types import ProviderResponse


class Provider(Protocol):
    """What the router needs from a model provider (FR-LLM-3).

    Adding a provider means one new file that implements this, plus an entry in
    app/llm/tasks.py (FR-LLM-10). Provider SDKs are imported only inside this package.
    """

    @property
    def name(self) -> str: ...

    @property
    def is_free_tier(self) -> bool: ...

    @property
    def supports_vision(self) -> bool: ...

    def estimate_cost(
        self, model: str, prompt: str, images: Sequence[bytes] | None, max_output_tokens: int
    ) -> Decimal:
        """The most this call could cost, before it is made. Zero on a free tier."""
        ...

    def actual_cost(self, model: str, input_tokens: int, output_tokens: int) -> Decimal:
        """The cost of a finished call, from the token counts the provider reported."""
        ...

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
        """Make one request. Raises TransientProviderError or PermanentProviderError."""
        ...
