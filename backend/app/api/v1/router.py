from fastapi import APIRouter

from app.api.v1 import (
    activity,
    api_keys,
    assistant,
    briefing,
    dashboard,
    decisions,
    food,
    gmail,
    health,
    jobs,
    me,
    push,
    settings,
    tasks,
    usage,
    wake,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(me.router)
api_router.include_router(tasks.router)
api_router.include_router(dashboard.router)
api_router.include_router(push.router)
api_router.include_router(settings.router)
api_router.include_router(usage.router)
api_router.include_router(api_keys.router)
api_router.include_router(assistant.router)
api_router.include_router(food.router)
api_router.include_router(decisions.router)
api_router.include_router(gmail.router)
api_router.include_router(jobs.router)
api_router.include_router(briefing.router)
api_router.include_router(wake.router)
api_router.include_router(activity.router)
