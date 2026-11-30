import asyncio
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from google import genai
from google.genai import errors, types

from app.llm.errors import PermanentProviderError, TransientProviderError
from app.llm.providers.gemini import GeminiProvider, detect_mime_type

MODEL = "gemini-3.5-flash-lite"
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 20
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
WEBP = b"RIFF" + b"0000" + b"WEBP" + b"0" * 20


def make_response(
    text: str | None = '{"ok": true}',
    *,
    prompt_tokens: int | None = 10,
    candidate_tokens: int | None = 5,
    thought_tokens: int | None = 20,
    finish_reason: types.FinishReason = types.FinishReason.STOP,
    block_reason: types.BlockedReason | None = None,
    with_usage: bool = True,
) -> types.GenerateContentResponse:
    parts = [types.Part.from_text(text=text)] if text is not None else []
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(content=types.Content(parts=parts), finish_reason=finish_reason)
        ],
        prompt_feedback=(
            types.GenerateContentResponsePromptFeedback(block_reason=block_reason)
            if block_reason
            else None
        ),
        usage_metadata=(
            types.GenerateContentResponseUsageMetadata(
                prompt_token_count=prompt_tokens,
                candidates_token_count=candidate_tokens,
                thoughts_token_count=thought_tokens,
            )
            if with_usage
            else None
        ),
    )


class FakeModels:
    def __init__(self, outcome: types.GenerateContentResponse | Exception) -> None:
        self.outcome = outcome
        self.calls: list[dict[str, Any]] = []

    async def generate_content(self, **kwargs: Any) -> types.GenerateContentResponse:
        self.calls.append(kwargs)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def make_provider(
    outcome: types.GenerateContentResponse | Exception, tier: str = "free"
) -> tuple[GeminiProvider, FakeModels]:
    models = FakeModels(outcome)
    client = SimpleNamespace(aio=SimpleNamespace(models=models))
    provider = GeminiProvider(
        api_key="unused",
        tier="paid" if tier == "paid" else "free",
        client=client,  # type: ignore[arg-type]
    )
    return provider, models


async def call(provider: GeminiProvider, **overrides: Any) -> Any:
    arguments: dict[str, Any] = {
        "model": MODEL,
        "prompt": "hello",
        "images": None,
        "max_output_tokens": 100,
        "timeout_seconds": 1.0,
        "json_output": False,
    }
    return await provider.call(**{**arguments, **overrides})


# --- Basics -----------------------------------------------------------------------------


def test_provider_identity_follows_the_tier() -> None:
    free, _ = make_provider(make_response(), "free")
    paid, _ = make_provider(make_response(), "paid")

    assert (free.name, free.supports_vision) == ("gemini", True)
    assert free.is_free_tier is True
    assert paid.is_free_tier is False


def test_a_provider_builds_its_own_client_when_none_is_given() -> None:
    provider = GeminiProvider(api_key="test-key", tier="free")

    assert isinstance(provider._client, genai.Client)


@pytest.mark.parametrize(
    ("data", "expected"),
    [(JPEG, "image/jpeg"), (PNG, "image/png"), (WEBP, "image/webp"), (b"unknown", "image/jpeg")],
)
def test_image_type_is_detected_from_the_first_bytes(data: bytes, expected: str) -> None:
    assert detect_mime_type(data) == expected


# --- Costs ------------------------------------------------------------------------------


def test_free_tier_costs_nothing() -> None:
    provider, _ = make_provider(make_response(), "free")

    assert provider.estimate_cost(MODEL, "a" * 4000, [JPEG], 2048) == Decimal(0)
    assert provider.actual_cost(MODEL, 5000, 2000) == Decimal(0)


def test_paid_tier_costs_follow_the_price_table() -> None:
    provider, _ = make_provider(make_response(), "paid")

    assert provider.actual_cost(MODEL, 1000, 200) == Decimal("0.000800")
    assert provider.estimate_cost(MODEL, "a" * 400, None, 1000) > Decimal("0.0025")


def test_paid_estimate_grows_with_each_image() -> None:
    provider, _ = make_provider(make_response(), "paid")

    without_images = provider.estimate_cost(MODEL, "hello", None, 100)
    with_two_images = provider.estimate_cost(MODEL, "hello", [JPEG, JPEG], 100)

    assert with_two_images > without_images


def test_an_unpriced_model_cannot_be_used_on_the_paid_tier() -> None:
    provider, _ = make_provider(make_response(), "paid")

    with pytest.raises(LookupError):
        provider.estimate_cost("gemini-unpriced", "hello", None, 100)


# --- Successful calls -------------------------------------------------------------------


async def test_a_reply_reports_text_and_tokens_with_reasoning_counted_as_output() -> None:
    provider, _ = make_provider(
        make_response("hi", prompt_tokens=10, candidate_tokens=5, thought_tokens=20)
    )

    response = await call(provider)

    assert response.text == "hi"
    assert response.input_tokens == 10
    assert response.output_tokens == 25
    assert response.latency_ms >= 0


async def test_missing_token_counts_are_treated_as_zero() -> None:
    provider, _ = make_provider(
        make_response(prompt_tokens=None, candidate_tokens=None, thought_tokens=None)
    )

    response = await call(provider)

    assert (response.input_tokens, response.output_tokens) == (0, 0)


async def test_a_reply_without_usage_metadata_reports_zero_tokens() -> None:
    provider, _ = make_provider(make_response(with_usage=False))

    response = await call(provider)

    assert (response.input_tokens, response.output_tokens) == (0, 0)


async def test_json_output_sets_the_json_mime_type() -> None:
    provider, models = make_provider(make_response())

    await call(provider, json_output=True, max_output_tokens=321)

    config = models.calls[0]["config"]
    assert config.response_mime_type == "application/json"
    assert config.max_output_tokens == 321
    assert models.calls[0]["model"] == MODEL


async def test_plain_text_output_leaves_the_mime_type_unset() -> None:
    provider, models = make_provider(make_response())

    await call(provider, json_output=False)

    assert models.calls[0]["config"].response_mime_type is None


async def test_images_are_sent_after_the_prompt_with_their_detected_type() -> None:
    provider, models = make_provider(make_response())

    await call(provider, prompt="what is this", images=[JPEG, PNG])

    parts = models.calls[0]["contents"]
    assert parts[0].text == "what is this"
    assert [part.inline_data.mime_type for part in parts[1:]] == ["image/jpeg", "image/png"]
    assert parts[1].inline_data.data == JPEG


# --- Errors -----------------------------------------------------------------------------


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504, 408])
async def test_rate_limits_server_errors_and_timeouts_are_transient(status: int) -> None:
    provider, _ = make_provider(errors.APIError(status, {"error": {"message": "x"}}))

    with pytest.raises(TransientProviderError) as error:
        await call(provider)

    assert error.value.status_code == status
    assert error.value.error_code == f"HTTP_{status}"


@pytest.mark.parametrize("status", [400, 401, 403, 404])
async def test_client_errors_are_permanent(status: int) -> None:
    provider, _ = make_provider(errors.APIError(status, {"error": {"message": "x"}}))

    with pytest.raises(PermanentProviderError) as error:
        await call(provider)

    assert error.value.status_code == status
    assert error.value.error_code == f"HTTP_{status}"


async def test_a_slow_call_times_out_as_a_transient_error() -> None:
    class SlowModels:
        async def generate_content(self, **kwargs: Any) -> types.GenerateContentResponse:
            await asyncio.sleep(5)
            return make_response()

    client = SimpleNamespace(aio=SimpleNamespace(models=SlowModels()))
    provider = GeminiProvider(api_key="unused", tier="free", client=client)  # type: ignore[arg-type]

    with pytest.raises(TransientProviderError) as error:
        await call(provider, timeout_seconds=0.05)

    assert error.value.error_code == "TIMEOUT"


async def test_a_network_failure_is_transient() -> None:
    provider, _ = make_provider(httpx.ConnectError("refused"))

    with pytest.raises(TransientProviderError) as error:
        await call(provider)

    assert error.value.error_code == "CONNECTION_ERROR"
    assert error.value.status_code is None


async def test_a_blocked_prompt_is_a_permanent_refusal() -> None:
    provider, _ = make_provider(make_response(None, block_reason=types.BlockedReason.SAFETY))

    with pytest.raises(PermanentProviderError) as error:
        await call(provider)

    assert error.value.error_code == "CONTENT_REFUSED"


@pytest.mark.parametrize(
    "finish_reason",
    [
        types.FinishReason.SAFETY,
        types.FinishReason.PROHIBITED_CONTENT,
        types.FinishReason.BLOCKLIST,
        types.FinishReason.SPII,
        types.FinishReason.RECITATION,
        types.FinishReason.IMAGE_SAFETY,
    ],
)
async def test_a_reply_stopped_for_safety_is_a_permanent_refusal(
    finish_reason: types.FinishReason,
) -> None:
    provider, _ = make_provider(make_response("partial", finish_reason=finish_reason))

    with pytest.raises(PermanentProviderError) as error:
        await call(provider)

    assert error.value.error_code == "CONTENT_REFUSED"


async def test_running_out_of_room_is_not_a_refusal() -> None:
    provider, _ = make_provider(
        make_response('{"cut": ', finish_reason=types.FinishReason.MAX_TOKENS)
    )

    response = await call(provider)

    assert response.text == '{"cut": '


async def test_an_empty_reply_is_transient_so_it_is_retried() -> None:
    provider, _ = make_provider(make_response(None))

    with pytest.raises(TransientProviderError) as error:
        await call(provider)

    assert error.value.error_code == "EMPTY_RESPONSE"
