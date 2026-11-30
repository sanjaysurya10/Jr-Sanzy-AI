from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response

from app.api.deps import CurrentUser, DbSession, get_app_settings, get_notification_service
from app.core.config import Settings
from app.core.errors import AppError
from app.models.push_subscription import PushSubscription
from app.schemas.push import (
    PushSubscribeRequest,
    PushSubscriptionRead,
    PushTestResult,
    PushUnsubscribeRequest,
    VapidPublicKeyRead,
)
from app.services import push_subscription_service
from app.services.notification_service import NotificationKind, NotificationService

router = APIRouter(prefix="/push", tags=["push"])

AppSettings = Annotated[Settings, Depends(get_app_settings)]
Notifier = Annotated[NotificationService, Depends(get_notification_service)]


@router.get("/vapid-public-key", response_model=VapidPublicKeyRead)
def get_vapid_public_key(user: CurrentUser, settings: AppSettings) -> VapidPublicKeyRead:
    if not settings.push_configured:
        raise AppError(
            "PUSH_NOT_CONFIGURED",
            "Push notifications are not set up on the server",
            status_code=503,
        )
    return VapidPublicKeyRead(public_key=settings.vapid_public_key)


@router.post("/subscribe", response_model=PushSubscriptionRead, status_code=201)
def subscribe(
    db: DbSession,
    user: CurrentUser,
    data: PushSubscribeRequest,
    user_agent: Annotated[str | None, Header()] = None,
) -> PushSubscription:
    subscription = push_subscription_service.upsert_subscription(
        db, user_id=user.id, data=data, user_agent=user_agent
    )
    db.commit()
    return subscription


@router.delete("/subscribe", status_code=204)
def unsubscribe(db: DbSession, user: CurrentUser, data: PushUnsubscribeRequest) -> Response:
    # Idempotent: removing a subscription that is already gone is not an error.
    push_subscription_service.remove_subscription(db, user_id=user.id, endpoint=data.endpoint)
    db.commit()
    return Response(status_code=204)


@router.post("/test", response_model=PushTestResult)
def send_test_notification(db: DbSession, user: CurrentUser, notifier: Notifier) -> PushTestResult:
    result = notifier.send(
        db,
        user_id=user.id,
        kind=NotificationKind.TEST,
        title="Jr Sanzy",
        body="Test notification: push is working.",
        url="/settings",
    )
    db.commit()
    return PushTestResult(delivered=result.delivered, failed=result.failed, removed=result.removed)
