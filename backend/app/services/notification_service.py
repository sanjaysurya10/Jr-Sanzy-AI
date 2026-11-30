"""One place that sends notifications (architecture principle 4).

Callers use NotificationService.send(); channels decide how a notification reaches a device.
V1 has one channel, web_push. An apns channel can be added later as another
NotificationChannel without changing any caller.
"""

import json
import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from pywebpush import WebPushException, webpush
from requests import RequestException
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.time import utc_now
from app.models.push_subscription import PushSubscription
from app.services import push_subscription_service

logger = logging.getLogger(__name__)

GONE_STATUS_CODES = frozenset({404, 410})
PUSH_TTL_SECONDS = 24 * 60 * 60
PUSH_TIMEOUT_SECONDS = 10.0


class NotificationKind(StrEnum):
    TEST = "test"
    BRIEFING_READY = "briefing_ready"
    DECISIONS_PENDING = "decisions_pending"
    BUDGET_BLOCKED = "budget_blocked"
    INTEGRATION_NEEDS_RECONNECT = "integration_needs_reconnect"


@dataclass(frozen=True)
class Notification:
    kind: NotificationKind
    title: str
    body: str
    url: str = "/"

    def __post_init__(self) -> None:
        # The service worker opens this inside the app, so it must be an in-app path.
        if not self.url.startswith("/") or self.url.startswith("//"):
            raise ValueError("notification url must be a path inside the app")

    def to_payload(self) -> str:
        return json.dumps(
            {"kind": self.kind.value, "title": self.title, "body": self.body, "url": self.url}
        )


@dataclass(frozen=True)
class SendResult:
    delivered: int = 0
    failed: int = 0
    removed: int = 0

    def __add__(self, other: "SendResult") -> "SendResult":
        return SendResult(
            delivered=self.delivered + other.delivered,
            failed=self.failed + other.failed,
            removed=self.removed + other.removed,
        )


class NotificationChannel(Protocol):
    name: str

    def send(
        self, db: Session, *, user_id: uuid.UUID, notification: Notification
    ) -> SendResult: ...


class PushDeliveryError(Exception):
    """A push service refused or could not be reached. `status_code` is None for network errors."""

    def __init__(self, status_code: int | None) -> None:
        super().__init__(f"push delivery failed (status {status_code})")
        self.status_code = status_code


WebPushSender = Callable[[dict[str, Any], str], None]


def build_web_push_sender(settings: Settings) -> WebPushSender:
    def send(subscription_info: dict[str, Any], payload: str) -> None:
        try:
            webpush(
                subscription_info=subscription_info,
                data=payload,
                vapid_private_key=settings.vapid_private_key,
                # A fresh dict per call: the library adds audience and expiry to it.
                vapid_claims={"sub": settings.vapid_subject},
                ttl=PUSH_TTL_SECONDS,
                timeout=PUSH_TIMEOUT_SECONDS,
            )
        except WebPushException as exc:
            response = exc.response
            raise PushDeliveryError(response.status_code if response is not None else None) from exc
        except RequestException as exc:
            raise PushDeliveryError(None) from exc

    return send


class WebPushChannel:
    name = "web_push"

    def __init__(self, sender: WebPushSender, *, is_configured: bool) -> None:
        self._sender = sender
        self._is_configured = is_configured

    def send(self, db: Session, *, user_id: uuid.UUID, notification: Notification) -> SendResult:
        if not self._is_configured:
            raise AppError(
                "PUSH_NOT_CONFIGURED",
                "Push notifications are not set up on the server",
                status_code=503,
            )
        payload = notification.to_payload()
        result = SendResult()
        for subscription in push_subscription_service.list_subscriptions(db, user_id=user_id):
            result += self._send_to(db, subscription, payload)
        db.flush()
        return result

    def _send_to(self, db: Session, subscription: PushSubscription, payload: str) -> SendResult:
        subscription_info = {
            "endpoint": subscription.endpoint,
            "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
        }
        try:
            self._sender(subscription_info, payload)
        except PushDeliveryError as exc:
            if exc.status_code in GONE_STATUS_CODES:
                # The browser unsubscribed or the install was removed (FR-NOTIF-2).
                db.delete(subscription)
                return SendResult(removed=1)
            logger.warning("web_push_failed", extra={"status_code": exc.status_code})
            return SendResult(failed=1)
        subscription.last_success_at = utc_now()
        return SendResult(delivered=1)


class NotificationService:
    def __init__(self, channels: Sequence[NotificationChannel]) -> None:
        self._channels = tuple(channels)

    def send(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        kind: NotificationKind,
        title: str,
        body: str,
        url: str = "/",
    ) -> SendResult:
        notification = Notification(kind=kind, title=title, body=body, url=url)
        result = SendResult()
        for channel in self._channels:
            result += channel.send(db, user_id=user_id, notification=notification)
        return result


def build_notification_service(settings: Settings) -> NotificationService:
    return NotificationService(
        [WebPushChannel(build_web_push_sender(settings), is_configured=settings.push_configured)]
    )
