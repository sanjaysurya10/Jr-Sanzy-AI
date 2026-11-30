from fastapi import APIRouter

from app.api.v1 import dashboard, health, me, push, settings, tasks, usage

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(me.router)
api_router.include_router(tasks.router)
api_router.include_router(dashboard.router)
api_router.include_router(push.router)
api_router.include_router(settings.router)
api_router.include_router(usage.router)
