"""Importing this package registers every table on Base.metadata."""

from app.models.activity_log import ActivityLog
from app.models.api_key import ApiKey
from app.models.assistant_message import AssistantMessage, MessageChannel
from app.models.briefing import Briefing
from app.models.budget_change import BudgetChange
from app.models.decision import Decision, DecisionStatus
from app.models.email_item import EmailItem
from app.models.food_log import FoodLog, FoodSource
from app.models.idempotency_key import IdempotencyKey
from app.models.integration_token import IntegrationToken
from app.models.job_run import JobRun
from app.models.llm_usage import LlmUsage
from app.models.push_subscription import PushSubscription
from app.models.task import Task, TaskPriority, TaskSource, TaskStatus
from app.models.user import User
from app.models.user_settings import UserSettings
from app.models.wake_event import WakeEvent

__all__ = [
    "ActivityLog",
    "ApiKey",
    "AssistantMessage",
    "Briefing",
    "BudgetChange",
    "Decision",
    "DecisionStatus",
    "EmailItem",
    "FoodLog",
    "FoodSource",
    "IdempotencyKey",
    "IntegrationToken",
    "JobRun",
    "LlmUsage",
    "MessageChannel",
    "PushSubscription",
    "Task",
    "TaskPriority",
    "TaskSource",
    "TaskStatus",
    "User",
    "UserSettings",
    "WakeEvent",
]
