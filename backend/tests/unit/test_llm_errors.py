import pytest

from app.llm.errors import (
    AllProvidersFailed,
    BudgetExceeded,
    InvalidModelOutput,
    LLMError,
    NoEligibleProvider,
    PermanentProviderError,
    ProviderError,
    TransientProviderError,
    http_error_code,
    to_app_error,
)


def test_a_budget_block_becomes_a_402_that_names_the_task_but_nothing_else() -> None:
    error = to_app_error(BudgetExceeded("briefing", "gemini"))

    assert (error.status_code, error.code) == (402, "BUDGET_EXCEEDED")
    assert error.details == {"task": "briefing"}
    assert "gemini" not in error.message


@pytest.mark.parametrize(
    "failure",
    [
        AllProvidersFailed("briefing"),
        NoEligibleProvider("briefing"),
        InvalidModelOutput("briefing"),
        TransientProviderError("HTTP_500", status_code=500),
        PermanentProviderError("HTTP_400", status_code=400),
    ],
)
def test_every_other_failure_becomes_a_503_ai_unavailable(failure: LLMError) -> None:
    error = to_app_error(failure)

    assert (error.status_code, error.code) == (503, "AI_UNAVAILABLE")
    assert error.details == {}


def test_provider_errors_carry_their_code_and_status() -> None:
    error = TransientProviderError("HTTP_429", status_code=429)

    assert isinstance(error, ProviderError)
    assert (error.error_code, error.status_code) == ("HTTP_429", 429)
    assert TransientProviderError("TIMEOUT").status_code is None


def test_http_codes_are_stored_in_a_fixed_format() -> None:
    assert http_error_code(503) == "HTTP_503"
