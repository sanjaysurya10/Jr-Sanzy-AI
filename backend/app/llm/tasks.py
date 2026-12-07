"""Which providers and limits each task uses (FR-LLM-2).

Changing a model or adding a provider to a chain happens here and in providers/; no feature
code changes (FR-LLM-10). Output limits leave room for the model's own reasoning tokens, which
count as output.
"""

from app.llm.types import ProviderChoice, TaskConfig, TaskType

GEMINI_MODEL = "gemini-3.5-flash-lite"

TASK_CONFIGS: dict[TaskType, TaskConfig] = {
    TaskType.FOOD_ESTIMATE: TaskConfig(
        chain=(ProviderChoice("gemini", GEMINI_MODEL),),
        max_output_tokens=2048,
        timeout_seconds=30,
        needs_vision=True,
    ),
    TaskType.EMAIL_TRIAGE: TaskConfig(
        chain=(ProviderChoice("gemini", GEMINI_MODEL),),
        max_output_tokens=1024,
        timeout_seconds=20,
        needs_vision=False,
    ),
    TaskType.BRIEFING: TaskConfig(
        chain=(ProviderChoice("gemini", GEMINI_MODEL),),
        max_output_tokens=2048,
        timeout_seconds=30,
        needs_vision=False,
    ),
    TaskType.VOICE_INTENT: TaskConfig(
        chain=(ProviderChoice("gemini", GEMINI_MODEL),),
        max_output_tokens=1024,
        timeout_seconds=15,
        needs_vision=False,
    ),
}
