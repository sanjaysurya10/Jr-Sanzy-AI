"""The model router: the only way any feature talks to a model (FR-LLM-1..8).

For each provider in a task's chain the router skips ineligible ones, asks the budget controller
for permission before every call, calls with a timeout, retries a transient failure once, and
validates structured output with one repair attempt. Every attempt writes an llm_usage row.

Database work uses short sessions of its own, so a usage row survives even if the caller's
transaction is rolled back, and runs in a worker thread so it never stalls the event loop.
"""

import asyncio
import json
import logging
import re
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TypeVar

import anyio.to_thread
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.llm import usage
from app.llm.budget import BudgetController
from app.llm.errors import (
    CODE_BUDGET_EXCEEDED,
    CODE_INVALID_OUTPUT,
    CODE_NO_ELIGIBLE_PROVIDER,
    CODE_TIMEOUT,
    CODE_UNEXPECTED,
    AllProvidersFailed,
    BudgetExceeded,
    InvalidModelOutput,
    NoEligibleProvider,
    ProviderError,
    TransientProviderError,
)
from app.llm.prompt_library import PromptLibrary
from app.llm.providers.base import Provider
from app.llm.providers.gemini import GeminiProvider
from app.llm.tasks import TASK_CONFIGS
from app.llm.types import LLMResult, PromptInput, ProviderResponse, TaskConfig, TaskType
from app.llm.usage import AttemptRecord
from app.services.notification_service import NotificationKind, NotificationService

logger = logging.getLogger(__name__)

T = TypeVar("T")

RETRY_DELAY_SECONDS = 2.0
MAX_ERROR_SUMMARY_LENGTH = 500
NO_PROVIDER = "none"
FEATURE_NAMES = {
    TaskType.FOOD_ESTIMATE: "Food logging",
    TaskType.EMAIL_TRIAGE: "Email triage",
    TaskType.BRIEFING: "The daily briefing",
    TaskType.VOICE_INTENT: "Voice commands",
}
_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


class _InvalidOutput(Exception):
    """Internal: the reply was text, but not valid for the schema."""

    def __init__(self, summary: str) -> None:
        super().__init__(summary)
        self.summary = summary


@dataclass(frozen=True)
class _CallOutcome:
    response: ProviderResponse
    usage_id: uuid.UUID
    parsed: BaseModel | None
    estimated_cost: Decimal
    actual_cost: Decimal


@dataclass(frozen=True)
class _Request:
    """What stays the same across every attempt of one generate() call."""

    task: TaskType
    config: TaskConfig
    images: list[bytes]
    schema: type[BaseModel] | None
    user_id: uuid.UUID
    sensitive: bool


class _Attempts:
    """Numbers the attempts of one generate() call: 1, 2, 3..."""

    def __init__(self) -> None:
        self._count = 0

    def next(self) -> int:
        self._count += 1
        return self._count


def _json_instructions(schema: type[BaseModel]) -> str:
    return (
        "\n\nReply with a single JSON object and nothing else: no markdown fences, no commentary. "
        f"It must match this JSON Schema:\n{json.dumps(schema.model_json_schema())}"
    )


def _summarise_validation_error(error: ValidationError) -> str:
    # Locations and messages only: the rejected values themselves are never repeated.
    parts = [
        f"{'.'.join(str(part) for part in item['loc']) or 'reply'}: {item['msg']}"
        for item in error.errors()
    ]
    return "; ".join(parts)[:MAX_ERROR_SUMMARY_LENGTH]


def _parse(text: str, schema: type[BaseModel]) -> BaseModel:
    fenced = _FENCE.match(text)
    candidate = fenced.group(1) if fenced else text.strip()
    try:
        return schema.model_validate_json(candidate)
    except ValidationError as error:
        raise _InvalidOutput(_summarise_validation_error(error)) from error


class LLMRouter:
    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        providers: Mapping[str, Provider],
        budget: BudgetController,
        prompts: PromptLibrary,
        tasks: Mapping[TaskType, TaskConfig] = TASK_CONFIGS,
        notifier: NotificationService | None = None,
        retry_delay_seconds: float = RETRY_DELAY_SECONDS,
    ) -> None:
        self._session_factory = session_factory
        self._providers = providers
        self._budget = budget
        self._prompts = prompts
        self._tasks = tasks
        self._notifier = notifier
        self._retry_delay_seconds = retry_delay_seconds

    async def generate(
        self,
        task: TaskType,
        prompt: PromptInput,
        *,
        user_id: uuid.UUID,
        sensitive: bool,
        response_schema: type[BaseModel] | None = None,
        images: list[bytes] | None = None,
    ) -> LLMResult:
        config = self._tasks[task]
        image_list = list(images or [])
        if image_list and not config.needs_vision:
            raise ValueError(f"task {task.value} does not accept images")

        text = self._prompts.render(prompt)
        if response_schema is not None:
            text += _json_instructions(response_schema)

        request = _Request(task, config, image_list, response_schema, user_id, sensitive)
        attempts = _Attempts()
        any_eligible = False
        last_transient: TransientProviderError | None = None
        for choice in config.chain:
            provider = self._providers.get(choice.provider)
            if provider is None:
                continue
            if sensitive and provider.is_free_tier:
                continue  # Free tiers may train on what they receive (FR-LLM-4, privacy rule).
            if image_list and not provider.supports_vision:
                continue
            any_eligible = True
            try:
                return await self._run_provider(provider, choice.model, text, request, attempts)
            except TransientProviderError as error:
                last_transient = error  # Fall through to the next provider in the chain.

        if not any_eligible:
            await self._record_blocked(
                AttemptRecord(
                    user_id=user_id,
                    task=task.value,
                    provider=NO_PROVIDER,
                    model=NO_PROVIDER,
                    status=usage.STATUS_BLOCKED,
                    sensitive=sensitive,
                    attempt=attempts.next(),
                    estimated_cost=Decimal(0),
                    error_code=CODE_NO_ELIGIBLE_PROVIDER,
                ),
                task,
            )
            raise NoEligibleProvider(task.value)
        raise AllProvidersFailed(task.value) from last_transient

    async def _run_provider(
        self,
        provider: Provider,
        model: str,
        prompt: str,
        request: _Request,
        attempts: _Attempts,
    ) -> LLMResult:
        try:
            outcome = await self._with_one_retry(
                lambda: self._call_once(provider, model, prompt, request, attempts)
            )
        except _InvalidOutput as invalid:
            repair_prompt = (
                f"{prompt}\n\nYour previous reply was rejected: {invalid.summary}. "
                "Reply again with only the corrected JSON object."
            )
            try:
                outcome = await self._call_once(provider, model, repair_prompt, request, attempts)
            except _InvalidOutput as still_invalid:
                raise InvalidModelOutput(request.task.value) from still_invalid

        return LLMResult(
            text=outcome.response.text,
            parsed=outcome.parsed,
            provider=provider.name,
            model=model,
            input_tokens=outcome.response.input_tokens,
            output_tokens=outcome.response.output_tokens,
            estimated_cost_eur=outcome.estimated_cost,
            actual_cost_eur=outcome.actual_cost,
            latency_ms=outcome.response.latency_ms,
            usage_id=outcome.usage_id,
        )

    async def _with_one_retry(self, make_call: Callable[[], Awaitable[T]]) -> T:
        """A transient failure is retried once on the same provider after a short wait."""
        try:
            return await make_call()
        except TransientProviderError:
            await asyncio.sleep(self._retry_delay_seconds)
            return await make_call()

    async def _call_once(
        self,
        provider: Provider,
        model: str,
        prompt: str,
        request: _Request,
        attempts: _Attempts,
    ) -> _CallOutcome:
        """One provider call: budget check first, then the call, then exactly one usage row."""
        config = request.config
        estimated = provider.estimate_cost(model, prompt, request.images, config.max_output_tokens)
        record = AttemptRecord(
            user_id=request.user_id,
            task=request.task.value,
            provider=provider.name,
            model=model,
            status=usage.STATUS_OK,
            sensitive=request.sensitive,
            attempt=attempts.next(),
            estimated_cost=estimated,
        )

        allowed = await self._in_session(
            lambda db: self._budget.allows(db, request.user_id, estimated)
        )
        if not allowed:
            await self._record_blocked(
                replace(record, status=usage.STATUS_BLOCKED, error_code=CODE_BUDGET_EXCEEDED),
                request.task,
            )
            raise BudgetExceeded(request.task.value, provider.name)

        try:
            response = await asyncio.wait_for(
                provider.call(
                    model=model,
                    prompt=prompt,
                    images=request.images or None,
                    max_output_tokens=config.max_output_tokens,
                    timeout_seconds=config.timeout_seconds,
                    json_output=request.schema is not None,
                ),
                timeout=config.timeout_seconds,
            )
        except TimeoutError as error:
            await self._record_error(record, CODE_TIMEOUT)
            raise TransientProviderError(CODE_TIMEOUT) from error
        except ProviderError as error:
            await self._record_error(record, error.error_code)
            raise
        except Exception:
            await self._record_error(record, CODE_UNEXPECTED)
            raise

        actual = provider.actual_cost(model, response.input_tokens, response.output_tokens)
        measured = replace(
            record,
            actual_cost=actual,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            latency_ms=response.latency_ms,
        )
        parsed: BaseModel | None = None
        if request.schema is not None:
            try:
                parsed = _parse(response.text, request.schema)
            except _InvalidOutput:
                # The call happened and was billed, so it is recorded as an error with its cost.
                await self._record_error(measured, CODE_INVALID_OUTPUT)
                raise
        usage_id = await self._in_session(lambda db: usage.record_attempt(db, measured).id)
        return _CallOutcome(response, usage_id, parsed, estimated, actual)

    async def _record_error(self, record: AttemptRecord, error_code: str) -> None:
        failed = replace(record, status=usage.STATUS_ERROR, error_code=error_code)
        await self._in_session(lambda db: usage.record_attempt(db, failed).id)

    async def _record_blocked(self, record: AttemptRecord, task: TaskType) -> None:
        def work(db: Session) -> bool:
            usage.record_attempt(db, record)
            if record.error_code != CODE_BUDGET_EXCEEDED:
                return False
            return self._budget.record_block(db, record.user_id, task=task.value)

        is_first_block_today = await self._in_session(work)
        if is_first_block_today:
            await self._notify_blocked(record.user_id, task)

    async def _notify_blocked(self, user_id: uuid.UUID, task: TaskType) -> None:
        notifier = self._notifier
        if notifier is None:
            return

        def send(db: Session) -> None:
            notifier.send(
                db,
                user_id=user_id,
                kind=NotificationKind.BUDGET_BLOCKED,
                title="Jr Sanzy",
                body=f"AI budget reached: {FEATURE_NAMES[task]} was blocked.",
                url="/settings",
            )

        try:
            await self._in_session(send)
        except Exception:  # A failed push must never hide the budget error being raised.
            logger.warning("budget_blocked_notification_failed")

    async def _in_session(self, work: Callable[[Session], T]) -> T:
        def run() -> T:
            with self._session_factory() as session:
                result = work(session)
                session.commit()
                return result

        return await anyio.to_thread.run_sync(run)


def build_llm_router(
    settings: Settings,
    session_factory: sessionmaker[Session],
    notifier: NotificationService | None = None,
) -> LLMRouter:
    providers: dict[str, Provider] = {}
    if settings.gemini_api_key:
        providers["gemini"] = GeminiProvider(
            api_key=settings.gemini_api_key, tier=settings.gemini_tier
        )
    return LLMRouter(
        session_factory=session_factory,
        providers=providers,
        budget=BudgetController(),
        prompts=PromptLibrary(),
        notifier=notifier,
    )
