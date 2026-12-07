"""Voice and text commands (PRD 4.15). Each intent maps to a task service function
(FR-VOICE-3). Direct commands run immediately and can be undone for 10 minutes (FR-VOICE-4)."""

import uuid
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import anyio.to_thread
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.pagination import decode_cursor, encode_cursor
from app.core.time import to_user_local, utc_now
from app.llm.errors import LLMError
from app.llm.router import LLMRouter
from app.llm.types import PromptInput, TaskType
from app.models.assistant_message import AssistantMessage, MessageChannel
from app.models.food_log import FoodSource
from app.models.idempotency_key import IdempotencyKey
from app.models.task import TaskPriority, TaskStatus
from app.models.user import User
from app.schemas.assistant import AssistantReply, Intent, VoiceIntent
from app.schemas.food import FoodEstimate
from app.schemas.tasks import TaskCreate, TaskUpdate
from app.services import briefing_service, food_service, task_service, voice_rules
from app.services.notification_service import NotificationService

MINIMUM_CONFIDENCE = 0.6
UNDO_WINDOW = timedelta(minutes=10)
DUPLICATE_WINDOW = timedelta(seconds=60)
IDEMPOTENCY_WINDOW = timedelta(hours=24)
ENDPOINT = "assistant.message"
ACTION_TASK_ADDED = "task_added"
ACTION_TASK_COMPLETED = "task_completed"
ACTION_FOOD_LOGGED = "food_logged"
END_OF_DAY = time(23, 59)
MAX_TITLE_LENGTH = 200
SPOKEN_TASK_COUNT = 3

IN_PROGRESS_REPLY = "I'm still working on that one."
NO_BRIEFING_REPLY = "There is no briefing yet today."
FOOD_FAILED_REPLY = "I couldn't estimate that food right now."
UNKNOWN_REPLY = "I didn't catch that. Do you want to add a task or hear what's on today?"
AI_DOWN_REPLY = "AI isn't available right now. Say add task, or ask what's on today."


@dataclass(frozen=True)
class _Outcome:
    reply_text: str
    reply_detail: str | None = None
    action_type: str | None = None
    target_id: uuid.UUID | None = None


def _to_reply(message: AssistantMessage) -> AssistantReply:
    return AssistantReply(
        reply_text=message.reply_text or IN_PROGRESS_REPLY,
        reply_detail=message.reply_detail,
        intent=Intent(message.intent) if message.intent else None,
        action_id=message.action_id,
    )


def _claim(
    db: Session,
    *,
    user_id: uuid.UUID,
    text: str,
    channel: MessageChannel,
    idempotency_key: str | None,
    now: datetime,
) -> tuple[AssistantMessage, bool]:
    """Return an earlier message for a repeat request (FR-IDEM-1, 2), or a new one."""
    # One claim at a time per user, so two copies of a request cannot both pass the check.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(str(user_id)))))

    record: IdempotencyKey | None = None
    if idempotency_key is not None:
        record = db.scalars(
            select(IdempotencyKey).where(
                IdempotencyKey.user_id == user_id,
                IdempotencyKey.key == idempotency_key,
                IdempotencyKey.endpoint == ENDPOINT,
            )
        ).first()
        if record is not None and record.created_at > now - IDEMPOTENCY_WINDOW:
            earlier = db.get(AssistantMessage, record.resource_id)
            if earlier is not None:
                db.commit()
                return earlier, False
    else:
        # Shortcuts cannot reuse a key between runs, so repeats are matched by content.
        duplicate = db.scalars(
            select(AssistantMessage)
            .where(
                AssistantMessage.user_id == user_id,
                func.lower(AssistantMessage.text) == text.lower(),
                AssistantMessage.created_at > now - DUPLICATE_WINDOW,
                AssistantMessage.undone_at.is_(None),
            )
            .order_by(AssistantMessage.created_at.desc())
        ).first()
        if duplicate is not None:
            db.commit()
            return duplicate, False

    message = AssistantMessage(user_id=user_id, text=text, channel=channel.value)
    db.add(message)
    db.flush()
    if idempotency_key is not None:
        if record is None:
            db.add(
                IdempotencyKey(
                    user_id=user_id,
                    key=idempotency_key,
                    endpoint=ENDPOINT,
                    resource_id=message.id,
                )
            )
        else:
            record.resource_id = message.id
            record.created_at = now
    db.commit()
    return message, True


async def _interpret(
    llm: LLMRouter, *, user_id: uuid.UUID, command: str, local_now: datetime
) -> tuple[VoiceIntent, bool]:
    """The intent and whether AI produced it."""
    prompt = PromptInput(
        "voice_intent",
        {"now": local_now.strftime("%A %Y-%m-%d %H:%M"), "command": command},
    )
    try:
        # sensitive=False is the user's decision (docs/decisions/0004).
        result = await llm.generate(
            TaskType.VOICE_INTENT,
            prompt,
            user_id=user_id,
            sensitive=False,
            response_schema=VoiceIntent,
        )
    except LLMError:
        return voice_rules.parse(command, today=local_now.date()), False
    assert isinstance(result.parsed, VoiceIntent)  # noqa: S101
    return result.parsed, True


def _spoken_day(due: datetime, local_now: datetime) -> str:
    days = (due.date() - local_now.date()).days
    if days == 0:
        return "today"
    if days == 1:
        return "tomorrow"
    return f"on {due.strftime('%A')} {due.day} {due.strftime('%B')}"


def _add_task(db: Session, *, user: User, intent: VoiceIntent, local_now: datetime) -> _Outcome:
    title = (intent.title or "").strip()[:MAX_TITLE_LENGTH]
    if not title:
        return _Outcome("What should the task be called?")
    due: datetime | None = None
    if intent.due_date is not None:
        due = datetime.combine(
            intent.due_date,
            (intent.due_time or END_OF_DAY).replace(tzinfo=None),
            tzinfo=ZoneInfo(user.timezone),
        )
    priority = intent.priority or TaskPriority.NORMAL
    task = task_service.create_task(
        db, user_id=user.id, data=TaskCreate(title=title, priority=priority, due_at=due)
    )
    due_words = f", due {_spoken_day(due, local_now)}" if due else ""
    return _Outcome(
        f"Added a {priority.value} priority task: {title}{due_words}.",
        action_type=ACTION_TASK_ADDED,
        target_id=task.id,
    )


def _complete_task(db: Session, *, user: User, intent: VoiceIntent) -> _Outcome:
    words = (intent.title or "").strip()
    if not words:
        return _Outcome("Which task did you finish?")
    matches = task_service.find_open_tasks(db, user_id=user.id, words=words)
    if not matches:
        return _Outcome(f"I couldn't find an open task matching {words}.")
    if len(matches) > 1:
        return _Outcome(
            "More than one task matches. Which one do you mean?",
            reply_detail="\n".join(task.title for task in matches),
        )
    task = task_service.update_task(
        db, user_id=user.id, task_id=matches[0].id, data=TaskUpdate(status=TaskStatus.DONE)
    )
    return _Outcome(
        f"Marked {task.title} as done.", action_type=ACTION_TASK_COMPLETED, target_id=task.id
    )


def _list_today(db: Session, *, user: User, local_now: datetime) -> _Outcome:
    tomorrow = datetime.combine(
        local_now.date() + timedelta(days=1), time.min, tzinfo=ZoneInfo(user.timezone)
    )
    tasks = task_service.list_agenda(db, user_id=user.id, due_before=tomorrow)
    if not tasks:
        return _Outcome("Nothing urgent today.")
    spoken = ", ".join(task.title for task in tasks[:SPOKEN_TASK_COUNT])
    remaining = len(tasks) - SPOKEN_TASK_COUNT
    more = f", and {remaining} more" if remaining > 0 else ""
    noun = "thing" if len(tasks) == 1 else "things"
    return _Outcome(
        f"You have {len(tasks)} {noun} today: {spoken}{more}.",
        reply_detail="\n".join(f"{task.title} ({task.priority.value})" for task in tasks),
    )


def _log_food(db: Session, *, user: User, food: FoodEstimate | None, said: str) -> _Outcome:
    if food is None:
        return _Outcome(FOOD_FAILED_REPLY)
    if not food.items:
        return _Outcome("What did you eat?")
    log = food_service.create_log(
        db, user_id=user.id, items=food.items, source=FoodSource.VOICE, note=said
    )
    return _Outcome(
        food_service.summary_text(db, user=user, log=log),
        reply_detail="\n".join(item.name for item in food.items),
        action_type=ACTION_FOOD_LOGGED,
        target_id=log.id,
    )


def _act(
    db: Session,
    *,
    user: User,
    intent: VoiceIntent,
    used_ai: bool,
    local_now: datetime,
    food: FoodEstimate | None,
    said: str,
) -> _Outcome:
    if intent.intent == Intent.UNKNOWN:
        return _Outcome(UNKNOWN_REPLY if used_ai else AI_DOWN_REPLY)
    if intent.confidence < MINIMUM_CONFIDENCE:
        return _Outcome("I'm not sure what you meant. Can you say it another way?")
    if intent.intent == Intent.ADD_TASK:
        return _add_task(db, user=user, intent=intent, local_now=local_now)
    if intent.intent == Intent.COMPLETE_TASK:
        return _complete_task(db, user=user, intent=intent)
    if intent.intent == Intent.LIST_TODAY:
        return _list_today(db, user=user, local_now=local_now)
    if intent.intent == Intent.LOG_FOOD_TEXT:
        return _log_food(db, user=user, food=food, said=said)
    if intent.intent in (Intent.GET_BRIEFING, Intent.GENERATE_BRIEFING):
        briefing = briefing_service.current(db, user_id=user.id, day=local_now.date())
        if briefing is None:
            return _Outcome(NO_BRIEFING_REPLY)
        return _Outcome(briefing.headline, reply_detail=briefing.full_text)
    return _Outcome(UNKNOWN_REPLY)


def _finish(
    db: Session,
    *,
    user: User,
    message: AssistantMessage,
    intent: VoiceIntent,
    used_ai: bool,
    local_now: datetime,
    food: FoodEstimate | None,
) -> AssistantReply:
    outcome = _act(
        db,
        user=user,
        intent=intent,
        used_ai=used_ai,
        local_now=local_now,
        food=food,
        said=message.text,
    )
    message.intent = intent.intent.value
    message.confidence = intent.confidence
    message.reply_text = outcome.reply_text
    message.reply_detail = outcome.reply_detail
    message.action_type = outcome.action_type
    message.action_id = uuid.uuid4() if outcome.action_type else None
    message.target_id = outcome.target_id
    db.commit()
    return _to_reply(message)


async def handle_message(
    db: Session,
    llm: LLMRouter,
    *,
    user: User,
    text: str,
    channel: MessageChannel,
    idempotency_key: str | None = None,
    now: datetime | None = None,
) -> AssistantReply:
    moment = now or utc_now()
    local_now = to_user_local(moment, user.timezone)
    message, is_new = await anyio.to_thread.run_sync(
        lambda: _claim(
            db,
            user_id=user.id,
            text=text,
            channel=channel,
            idempotency_key=idempotency_key,
            now=moment,
        )
    )
    if not is_new:
        return _to_reply(message)
    try:
        intent, used_ai = await _interpret(llm, user_id=user.id, command=text, local_now=local_now)
        if intent.intent in (Intent.GET_BRIEFING, Intent.GENERATE_BRIEFING) and (
            intent.confidence >= MINIMUM_CONFIDENCE
        ):
            # Asking for a briefing writes one if today has none; "generate" rewrites it.
            await briefing_service.generate(
                db,
                llm,
                NotificationService([]),
                user=user,
                trigger="manual",
                replace=intent.intent == Intent.GENERATE_BRIEFING,
            )
        food: FoodEstimate | None = None
        if intent.intent == Intent.LOG_FOOD_TEXT and intent.confidence >= MINIMUM_CONFIDENCE:
            try:
                food = await food_service.estimate(llm, user_id=user.id, context=text)
            except LLMError:
                food = None
        return await anyio.to_thread.run_sync(
            lambda: _finish(
                db,
                user=user,
                message=message,
                intent=intent,
                used_ai=used_ai,
                local_now=local_now,
                food=food,
            )
        )
    except Exception:
        # Drop the claim so a retry does the work instead of being told it is in progress.
        db.rollback()
        db.delete(message)
        db.commit()
        raise


def undo(db: Session, *, user_id: uuid.UUID, action_id: uuid.UUID, now: datetime) -> str:
    message = db.scalars(
        select(AssistantMessage)
        .where(AssistantMessage.action_id == action_id, AssistantMessage.user_id == user_id)
        .with_for_update()
    ).first()
    if message is None or message.target_id is None:
        raise AppError("ACTION_NOT_FOUND", "Action not found", status_code=404)
    if message.undone_at is not None:
        return "That was already undone."
    if now - message.created_at > UNDO_WINDOW:
        raise AppError("UNDO_EXPIRED", "Undo is only possible for 10 minutes", status_code=409)

    message.undone_at = now
    if message.action_type == ACTION_FOOD_LOGGED:
        try:
            food_service.delete_log(db, user_id=user_id, log_id=message.target_id)
        except AppError:
            db.flush()
            return "That food entry is already gone."
        return "Removed the food entry."
    try:
        task = task_service.get_task(db, user_id=user_id, task_id=message.target_id)
    except AppError:
        db.flush()
        return "That task is already gone."

    title = task.title
    if message.action_type == ACTION_TASK_ADDED:
        task_service.delete_task(db, user_id=user_id, task_id=task.id)
        reply = f"Removed the task: {title}."
    else:
        task_service.update_task(
            db, user_id=user_id, task_id=task.id, data=TaskUpdate(status=TaskStatus.TODO)
        )
        reply = f"Reopened the task: {title}."
    db.flush()
    return reply


def list_messages(
    db: Session, *, user_id: uuid.UUID, limit: int, cursor: str | None
) -> tuple[list[AssistantMessage], str | None]:
    offset = decode_cursor(cursor)
    rows = list(
        db.scalars(
            select(AssistantMessage)
            .where(AssistantMessage.user_id == user_id)
            .order_by(AssistantMessage.created_at.desc(), AssistantMessage.id.desc())
            .offset(offset)
            .limit(limit + 1)
        )
    )
    next_cursor = encode_cursor(offset + limit) if len(rows) > limit else None
    return rows[:limit], next_cursor
