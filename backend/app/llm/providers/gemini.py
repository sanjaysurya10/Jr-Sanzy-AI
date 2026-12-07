import asyncio
import time
from collections.abc import Sequence
from decimal import Decimal

import httpx
from google import genai
from google.genai import errors, types

from app.llm import pricing
from app.llm.errors import (
    CODE_CONNECTION_ERROR,
    CODE_CONTENT_REFUSED,
    CODE_EMPTY_RESPONSE,
    CODE_TIMEOUT,
    PermanentProviderError,
    TransientProviderError,
    http_error_code,
)
from app.llm.types import ProviderResponse

PROVIDER_NAME = "gemini"

# Finish reasons that mean the model declined or was blocked, not that it ran out of room.
REFUSAL_FINISH_REASONS = frozenset(
    {
        types.FinishReason.SAFETY,
        types.FinishReason.RECITATION,
        types.FinishReason.BLOCKLIST,
        types.FinishReason.PROHIBITED_CONTENT,
        types.FinishReason.SPII,
        types.FinishReason.IMAGE_SAFETY,
        types.FinishReason.IMAGE_PROHIBITED_CONTENT,
        types.FinishReason.IMAGE_RECITATION,
    }
)
TRANSIENT_STATUS_CODES = frozenset({408, 429})


def detect_mime_type(image: bytes) -> str:
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image.startswith(b"RIFF") and image[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def classify_status(status_code: int) -> type[TransientProviderError | PermanentProviderError]:
    if status_code in TRANSIENT_STATUS_CODES or status_code >= 500:
        return TransientProviderError
    return PermanentProviderError


class GeminiProvider:
    name = PROVIDER_NAME
    supports_vision = True

    def __init__(
        self, *, api_key: str, tier: pricing.Tier, client: genai.Client | None = None
    ) -> None:
        self._tier = tier
        self._client = client or genai.Client(api_key=api_key)

    @property
    def is_free_tier(self) -> bool:
        # Google may use free-tier content to improve its products; paid tier content is not.
        return self._tier == "free"

    def estimate_cost(
        self, model: str, prompt: str, images: Sequence[bytes] | None, max_output_tokens: int
    ) -> Decimal:
        price = pricing.price_for(self.name, model, self._tier)
        input_tokens = pricing.estimate_input_tokens(prompt, len(images or ()))
        return pricing.estimate_cost(price, input_tokens, max_output_tokens)

    def actual_cost(self, model: str, input_tokens: int, output_tokens: int) -> Decimal:
        price = pricing.price_for(self.name, model, self._tier)
        return pricing.actual_cost(price, input_tokens, output_tokens)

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
        contents: list[types.PartUnion] = [types.Part.from_text(text=prompt)]
        contents.extend(
            types.Part.from_bytes(data=image, mime_type=detect_mime_type(image))
            for image in images or ()
        )
        config = types.GenerateContentConfig(
            max_output_tokens=max_output_tokens,
            response_mime_type="application/json" if json_output else None,
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
        )

        started = time.perf_counter()
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=model, contents=list(contents), config=config
                ),
                timeout=timeout_seconds,
            )
        except TimeoutError as exc:
            raise TransientProviderError(CODE_TIMEOUT) from exc
        except errors.APIError as exc:
            raise classify_status(exc.code)(
                http_error_code(exc.code), status_code=exc.code
            ) from exc
        except httpx.HTTPError as exc:
            raise TransientProviderError(CODE_CONNECTION_ERROR) from exc
        latency_ms = round((time.perf_counter() - started) * 1000)

        self._raise_if_refused(response)
        text = response.text
        if not text:
            raise TransientProviderError(CODE_EMPTY_RESPONSE)

        usage = response.usage_metadata
        input_tokens = (usage.prompt_token_count or 0) if usage else 0
        # Reasoning ("thought") tokens are billed as output.
        output_tokens = (
            ((usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0))
            if usage
            else 0
        )
        return ProviderResponse(
            text=text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
        )

    @staticmethod
    def _raise_if_refused(response: types.GenerateContentResponse) -> None:
        feedback = response.prompt_feedback
        if feedback is not None and feedback.block_reason is not None:
            raise PermanentProviderError(CODE_CONTENT_REFUSED)
        for candidate in response.candidates or ():
            if candidate.finish_reason in REFUSAL_FINISH_REASONS:
                raise PermanentProviderError(CODE_CONTENT_REFUSED)
