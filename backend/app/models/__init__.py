"""Importing this package registers every table on Base.metadata."""

from app.models.activity_log import ActivityLog
from app.models.api_key import ApiKey
from app.models.budget_change import BudgetChange
from app.models.llm_usage import LlmUsage
from app.models.push_subscription import PushSubscription
from app.models.task import Task, TaskPriority, TaskSource, TaskStatus
from app.models.user import User
from app.models.user_settings import UserSettings

__all__ = [
    "ActivityLog",
    "ApiKey",
    "BudgetChange",
    "LlmUsage",
    "PushSubscription",
    "Task",
    "TaskPriority",
    "TaskSource",
    "TaskStatus",
    "User",
    "UserSettings",
]
