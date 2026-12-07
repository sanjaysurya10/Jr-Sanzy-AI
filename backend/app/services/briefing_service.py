"""The daily briefing (PRD 4.9). The AI writes it; rules write it when the AI cannot."""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import anyio.to_thread
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.time import to_user_local, utc_now
from app.llm.errors import LLMError
from app.llm.router import LLMRouter
from app.llm.types import PromptInput, TaskType
from app.models.briefing import Briefing
from app.models.email_item import EmailItem
from app.models.task import Task, TaskPriority, TaskSource, TaskStatus
from app.models.user import User
from app.schemas.briefing import BriefingOutput
from app.services import activity_service, decision_service, food_service
from app.services.notification_service import NotificationKind, NotificationService

LIST_LIMIT = 10
# A title taken from an email is email content, which must not reach a free tier.
EMAIL_TASK_TITLE = "A task from a job email"


@dataclass(frozen=True)
class Facts:
    today: date
    overdue: list[Task]
    due_today: list[Task]
    priority: list[Task]
    pending_decisions: int
    new_emails: int
    yesterday_food: str


def current(db: Session, *, user_id: uuid.UUID, day: date) -> Briefing | None:
    return db.scalars(
        select(Briefing).where(
            Briefing.user_id == user_id, Briefing.local_date == day, Briefing.is_current
        )
    ).first()


def today_for(user: User, now: datetime | None = None) -> date:
    return to_user_local(now or utc_now(), user.timezone).date()


def history(db: Session, *, user_id: uuid.UUID, limit: int = 60) -> list[Briefing]:
    statement = (
        select(Briefing)
        .where(Briefing.user_id == user_id)
        .order_by(Briefing.local_date.desc(), Briefing.version.desc())
        .limit(limit)
    )
    return list(db.scalars(statement))


def _gather(db: Session, *, user: User, now: datetime) -> Facts:
    today = today_for(user, now)
    zone = ZoneInfo(user.timezone)
    start = datetime.combine(today, time.min, tzinfo=zone)
    end = start + timedelta(days=1)
    open_tasks = list(
        db.scalars(
            select(Task)
            .where(Task.user_id == user.id, Task.status == TaskStatus.TODO)
            .order_by(Task.priority.asc(), Task.due_at.asc().nulls_last(), Task.created_at)
        )
    )
    last_briefing = db.scalar(
        select(func.max(Briefing.created_at)).where(Briefing.user_id == user.id)
    )
    new_emails = db.scalar(
        select(func.count(EmailItem.id)).where(
            EmailItem.user_id == user.id,
            EmailItem.created_at > (last_briefing or now - timedelta(days=1)),
        )
    )
    food = food_service.day_summary(db, user=user, day=today - timedelta(days=1))
    target = f" of {food.calorie_target}" if food.calorie_target else ""
    return Facts(
        today=today,
        overdue=[task for task in open_tasks if task.due_at and task.due_at < start],
        due_today=[task for task in open_tasks if task.due_at and start <= task.due_at < end],
        priority=[
            task
            for task in open_tasks
            if task.priority in (TaskPriority.CRITICAL, TaskPriority.HIGH)
        ],
        pending_decisions=decision_service.pending_count(db, user_id=user.id),
        new_emails=new_emails or 0,
        yesterday_food=(
            f"{food.totals.calories_kcal:.0f}{target} kcal"
            if food.totals.calories_kcal
            else "nothing logged"
        ),
    )


def _lines(tasks: list[Task]) -> str:
    titles = [
        EMAIL_TASK_TITLE if task.source == TaskSource.EMAIL else task.title
        for task in tasks[:LIST_LIMIT]
    ]
    return "\n".join(f"- {title}" for title in titles) or "none"


def rule_briefing(facts: Facts) -> BriefingOutput:
    """Counts and the top three titles (FR-BRIEF-6). Never leaves the server."""
    top: list[Task] = []
    for task in facts.overdue + facts.due_today + facts.priority:
        if task not in top:
            top.append(task)
    headline = f"{len(facts.due_today)} due today, {len(facts.overdue)} overdue."
    bullets = [task.title for task in top[:3]]
    if facts.pending_decisions:
        bullets.append(f"{facts.pending_decisions} waiting for your approval")
    if facts.new_emails:
        bullets.append(f"New job emails: {facts.new_emails}")
    return BriefingOutput(
        headline=headline,
        bullets=bullets[:5],
        full_text=f"{headline} Yesterday's food: {facts.yesterday_food}.",
    )


async def _write(llm: LLMRouter, *, user_id: uuid.UUID, facts: Facts) -> tuple[BriefingOutput, str]:
    try:
        result = await llm.generate(
            TaskType.BRIEFING,
            PromptInput(
                "briefing",
                {
                    "today": f"{facts.today:%A %d %B %Y}",
                    "overdue": _lines(facts.overdue),
                    "due_today": _lines(facts.due_today),
                    "priority_tasks": _lines(facts.priority),
                    "pending_decisions": str(facts.pending_decisions),
                    "new_emails": str(facts.new_emails),
                    "yesterday_food": facts.yesterday_food,
                },
            ),
            user_id=user_id,
            sensitive=False,
            response_schema=BriefingOutput,
        )
    except LLMError:
        return rule_briefing(facts), "fallback"
    assert isinstance(result.parsed, BriefingOutput)  # noqa: S101
    return result.parsed, "ai"


def _save(
    db: Session,
    *,
    user_id: uuid.UUID,
    day: date,
    output: BriefingOutput,
    source: str,
    trigger: str,
    replace: bool,
) -> tuple[Briefing, bool]:
    """(briefing, was it new). Locked so two triggers make one briefing."""
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(str(user_id)))))
    existing = current(db, user_id=user_id, day=day)
    if existing is not None and not replace:
        db.commit()
        return existing, False
    db.execute(
        update(Briefing)
        .where(Briefing.user_id == user_id, Briefing.local_date == day)
        .values(is_current=False)
    )
    versions = db.scalar(
        select(func.max(Briefing.version)).where(
            Briefing.user_id == user_id, Briefing.local_date == day
        )
    )
    briefing = Briefing(
        user_id=user_id,
        local_date=day,
        headline=output.headline[:200],
        bullets=[bullet[:200] for bullet in output.bullets[:5]],
        full_text=(output.full_text or output.headline)[:3000],
        source=source,
        trigger=trigger,
        version=(versions or 0) + 1,
        is_current=True,
    )
    db.add(briefing)
    db.flush()
    activity_service.record(
        db,
        user_id=user_id,
        actor=activity_service.ACTOR_SYSTEM,
        action="briefing.generated",
        entity_type="briefing",
        entity_id=briefing.id,
        details={"source": source, "trigger": trigger},
    )
    db.commit()
    return briefing, True


async def generate(
    db: Session,
    llm: LLMRouter,
    notifier: NotificationService,
    *,
    user: User,
    trigger: str,
    replace: bool = False,
) -> Briefing:
    """Today's briefing, written now unless one exists and `replace` is false."""
    now = utc_now()
    user_id = user.id
    day = today_for(user, now)
    if not replace:
        existing = await anyio.to_thread.run_sync(lambda: current(db, user_id=user_id, day=day))
        if existing is not None:
            return existing
    facts = await anyio.to_thread.run_sync(lambda: _gather(db, user=user, now=now))
    output, source = await _write(llm, user_id=user_id, facts=facts)

    def save() -> Briefing:
        briefing, is_new = _save(
            db,
            user_id=user_id,
            day=day,
            output=output,
            source=source,
            trigger=trigger,
            replace=replace,
        )
        if is_new:
            try:
                notifier.send(
                    db,
                    user_id=user_id,
                    kind=NotificationKind.BRIEFING_READY,
                    title="Your briefing is ready",
                    body=briefing.headline,
                    url="/",
                )
                db.commit()
            except AppError:
                pass  # Push is not set up; the dashboard still shows it.
        return briefing

    return await anyio.to_thread.run_sync(save)
