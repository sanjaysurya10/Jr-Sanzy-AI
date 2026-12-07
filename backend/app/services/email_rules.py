"""Filtering and scoring that needs no AI (FR-EMAIL-4, FR-EMAIL-12)."""

import re
from collections.abc import Iterable
from datetime import datetime
from email.utils import parseaddr

from app.schemas.email import EmailCategory
from app.schemas.settings import CareerProfile, EmailFilters

DEFAULT_KEYWORDS = ("interview", "application", "recruiter", "hiring", "vacancy", "job")
FIRST_SYNC_DAYS = 7


def sender_address(sender: str) -> str:
    return parseaddr(sender)[1].lower()


def _sender_in(address: str, entries: Iterable[str]) -> bool:
    """An entry is a full address or a domain."""
    for entry in entries:
        wanted = entry.lower().lstrip("@")
        if "@" in wanted:
            if address == wanted:
                return True
        elif address.endswith((f"@{wanted}", f".{wanted}")):
            return True
    return False


def _matches(term: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.IGNORECASE) is not None


def is_job_alert(sender: str, filters: EmailFilters) -> bool:
    """Exact address only: these are the emails a free tier may see (FR-EMAIL-6)."""
    return sender_address(sender) in {entry.lower() for entry in filters.job_alert_senders}


def _keywords(filters: EmailFilters) -> Iterable[str]:
    if filters.keywords or filters.allowed_senders:
        return filters.keywords
    return DEFAULT_KEYWORDS


def passes_filter(*, sender: str, subject: str, snippet: str, filters: EmailFilters) -> bool:
    address = sender_address(sender)
    if _sender_in(address, filters.blocked_senders):
        return False
    if _sender_in(address, filters.allowed_senders) or is_job_alert(sender, filters):
        return True
    text = f"{subject}\n{snippet}"
    return any(_matches(keyword, text) for keyword in _keywords(filters))


def _clean(term: str) -> str:
    return re.sub(r'["{}()]', "", term)


def build_query(filters: EmailFilters, *, since: datetime | None) -> str:
    """Gmail's search syntax; braces mean "any of"."""
    senders = [f"from:{_clean(s)}" for s in filters.allowed_senders + filters.job_alert_senders]
    words = [f'"{_clean(word)}"' for word in _keywords(filters)]
    age = f"after:{int(since.timestamp())}" if since else f"newer_than:{FIRST_SYNC_DAYS}d"
    terms = " ".join(senders + words)
    return f"{{{terms}}} {age}" if terms else age


def rule_score(
    *, sender: str, subject: str, snippet: str, profile: CareerProfile, filters: EmailFilters
) -> tuple[int, list[str]]:
    text = f"{subject}\n{snippet}"
    score = 0
    reasons: list[str] = []
    roles = [role for role in profile.target_roles if _matches(role, subject)]
    if roles:
        score += 40
        reasons.append(f"Target role in subject: {roles[0]}")
    found = [term for term in profile.skills + profile.locations if _matches(term, text)]
    if found:
        score += min(20 * len(found), 40)
        reasons.append(f"Mentions {', '.join(found[:3])}")
    if is_job_alert(sender, filters):
        score += 20
        reasons.append("From a job-alert sender")
    avoided = [word for word in profile.avoid_keywords if _matches(word, text)]
    if avoided:
        score -= 100
        reasons.insert(0, f"Contains a word you avoid: {avoided[0]}")
    return max(0, min(score, 100)), reasons[:3]


def rule_category(*, subject: str, score: int) -> EmailCategory:
    if _matches("interview", subject):
        return EmailCategory.INTERVIEW
    if _matches("deadline", subject) or _matches("closing date", subject):
        return EmailCategory.DEADLINE
    return EmailCategory.JOB_OPPORTUNITY if score > 0 else EmailCategory.OTHER
