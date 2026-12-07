"""Rule-based fallback for when AI is blocked or down (FR-VOICE-10): "add task ..." and
"what's on today"."""

import re
from datetime import date, timedelta

from app.models.task import TaskPriority
from app.schemas.assistant import Intent, VoiceIntent

_ADD_TASK = re.compile(
    r"^(?:please\s+)?add\s+(?:a\s+|an\s+)?(?:(?P<priority>critical|high|normal|low)"
    r"(?:[\s-]priority)?\s+)?task\b[\s:,]*(?:to\s+)?(?P<title>.*)$",
    re.IGNORECASE,
)
_LIST_TODAY = re.compile(
    r"^what(?:'s|\u2019s| is| do i have)\s+(?:on\s+|due\s+)?(?:for\s+)?today\b", re.IGNORECASE
)
_TRAILING_DAY = re.compile(r"(?:^|\s+)(?P<day>today|tomorrow)$", re.IGNORECASE)


def parse(command: str, *, today: date) -> VoiceIntent:
    cleaned = command.strip().rstrip(".!?").strip()
    if _LIST_TODAY.match(cleaned):
        return VoiceIntent(intent=Intent.LIST_TODAY, confidence=1)

    match = _ADD_TASK.match(cleaned)
    if match is None:
        return VoiceIntent(intent=Intent.UNKNOWN, confidence=0)

    title = match["title"].strip()
    due_date: date | None = None
    day = _TRAILING_DAY.search(title)
    if day is not None:
        due_date = today + timedelta(days=1 if day["day"].lower() == "tomorrow" else 0)
        title = title[: day.start()].strip()
    priority = match["priority"]
    return VoiceIntent(
        intent=Intent.ADD_TASK,
        confidence=1,
        title=title or None,
        priority=TaskPriority(priority.lower()) if priority else None,
        due_date=due_date,
    )
