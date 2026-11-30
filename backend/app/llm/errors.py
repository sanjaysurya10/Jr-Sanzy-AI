"""Error classes for the model router (FR-LLM-5).

Transient errors are retried once on the same provider and then fall through to the next
provider. Permanent errors stop the request. Budget and eligibility errors are raised by the
router itself, before any provider is called.
"""

from app.core.errors import AppError, ErrorCode

# Values stored in llm_usage.error_code.
CODE_TIMEOUT = "TIMEOUT"
CODE_CONNECTION_ERROR = "CONNECTION_ERROR"
CODE_EMPTY_RESPONSE = "EMPTY_RESPONSE"
CODE_CONTENT_REFUSED = "CONTENT_REFUSED"
CODE_INVALID_OUTPUT = "INVALID_OUTPUT"
CODE_BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
CODE_NO_ELIGIBLE_PROVIDER = "NO_ELIGIBLE_PROVIDER"
CODE_UNEXPECTED = "UNEXPECTED_ERROR"


def http_error_code(status_code: int) -> str:
    return f"HTTP_{status_code}"


class LLMError(Exception):
    """Base class for everything the model router raises."""


class ProviderError(LLMError):
    def __init__(self, error_code: str, *, status_code: int | None = None) -> None:
        super().__init__(f"provider error {error_code}")
        self.error_code = error_code
        self.status_code = status_code


class TransientProviderError(ProviderError):
    """Timeout, HTTP 429, HTTP 5xx or a connection problem: worth retrying."""


class PermanentProviderError(ProviderError):
    """HTTP 400, 401, 403 or refused content: retrying or switching provider will not help."""


class BudgetExceeded(LLMError):
    def __init__(self, task: str, provider: str) -> None:
        super().__init__(f"AI budget exceeded for {task} on {provider}")
        self.task = task
        self.provider = provider


class NoEligibleProvider(LLMError):
    """Every provider in the chain was skipped (not configured, free tier for sensitive data,
    or no vision support)."""

    def __init__(self, task: str) -> None:
        super().__init__(f"no eligible provider for {task}")
        self.task = task


class AllProvidersFailed(LLMError):
    def __init__(self, task: str) -> None:
        super().__init__(f"all providers failed for {task}")
        self.task = task


class InvalidModelOutput(LLMError):
    """The model's reply was not valid for the schema, even after one repair attempt."""

    def __init__(self, task: str) -> None:
        super().__init__(f"invalid model output for {task}")
        self.task = task


def to_app_error(error: LLMError) -> AppError:
    """The API error for an LLM failure (PRD 6.1). Messages never include model text."""
    if isinstance(error, BudgetExceeded):
        return AppError(
            ErrorCode.BUDGET_EXCEEDED,
            "The AI budget for today or this month is used up",
            details={"task": error.task},
        )
    return AppError(ErrorCode.AI_UNAVAILABLE, "The AI service is not available right now")
