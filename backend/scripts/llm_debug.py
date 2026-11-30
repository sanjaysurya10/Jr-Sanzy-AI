"""Make one real model call through the router and show the usage row it wrote.

    cd backend
    uv run python -m scripts.llm_debug            # an ordinary call
    uv run python -m scripts.llm_debug --sensitive  # shows a free tier refusing sensitive data

Needs GEMINI_API_KEY in backend/.env and at least one user in the database (sign in once).
This is the "real Gemini call logs a usage row" check from Phase 7. It prints costs, token
counts and codes, never the prompt.
"""

import argparse
import asyncio
import sys
import uuid

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import build_session_factory
from app.llm.errors import LLMError
from app.llm.router import build_llm_router
from app.llm.types import PromptInput, TaskType
from app.models.llm_usage import LlmUsage
from app.models.user import User

SAMPLE_FACTS = {
    "today": "Monday",
    "overdue": "- Submit visa renewal form (due yesterday)",
    "due_today": "- Prepare for backend interview",
    "priority_tasks": "- Submit visa renewal form (critical)\n- Prepare for the interview (high)",
    "pending_decisions": "1",
    "new_emails": "2",
    "yesterday_food": "1,900 of 2,200 kcal",
}


class DebugBriefing(BaseModel):
    headline: str
    bullets: list[str]
    full_text: str


def first_user_id(session: Session) -> uuid.UUID:
    user = session.scalars(select(User).order_by(User.created_at)).first()
    if user is None:
        sys.exit("No user in the database yet. Sign in to the app once, then run this again.")
    return user.id


def print_latest_usage_rows(session: Session, user_id: uuid.UUID, limit: int) -> None:
    rows = session.scalars(
        select(LlmUsage)
        .where(LlmUsage.user_id == user_id)
        .order_by(LlmUsage.created_at.desc())
        .limit(limit)
    ).all()
    print("\nLatest llm_usage rows (newest first):")
    for row in rows:
        print(
            f"  {row.created_at:%H:%M:%S} {row.status:7} {row.provider}/{row.model} "
            f"attempt={row.attempt} tokens={row.input_tokens}+{row.output_tokens} "
            f"est={row.estimated_cost_eur} actual={row.actual_cost_eur} "
            f"latency={row.latency_ms}ms sensitive={row.sensitive} error={row.error_code}"
        )


async def main(sensitive: bool) -> None:
    settings = get_settings()
    if not settings.gemini_api_key:
        sys.exit("GEMINI_API_KEY is not set in backend/.env. Create a key in Google AI Studio.")

    session_factory = build_session_factory(settings.database_url)
    with session_factory() as session:
        user_id = first_user_id(session)

    router = build_llm_router(settings, session_factory)
    print(f"Tier: {settings.gemini_tier}. Sensitive request: {sensitive}.")
    try:
        result = await router.generate(
            TaskType.BRIEFING,
            PromptInput("briefing", SAMPLE_FACTS),
            user_id=user_id,
            sensitive=sensitive,
            response_schema=DebugBriefing,
        )
    except LLMError as error:
        print(f"\nThe router refused or failed: {type(error).__name__}: {error}")
    else:
        print(f"\nOK via {result.provider}/{result.model} in {result.latency_ms} ms")
        print(f"Tokens: {result.input_tokens} in, {result.output_tokens} out")
        print(
            f"Cost: estimated {result.estimated_cost_eur} EUR, actual {result.actual_cost_eur} EUR"
        )
        if isinstance(result.parsed, DebugBriefing):
            print(f"Headline: {result.parsed.headline}")

    with session_factory() as session:
        print_latest_usage_rows(session, user_id, limit=4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--sensitive", action="store_true", help="mark the request sensitive (free tiers refuse)"
    )
    arguments = parser.parse_args()
    asyncio.run(main(arguments.sensitive))
