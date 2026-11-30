import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.push_subscription import PushSubscription
from app.schemas.push import PushSubscribeRequest

MAX_USER_AGENT_LENGTH = 300


def upsert_subscription(
    db: Session,
    *,
    user_id: uuid.UUID,
    data: PushSubscribeRequest,
    user_agent: str | None,
) -> PushSubscription:
    """Store a subscription. An endpoint identifies one browser install, so subscribing again
    updates the keys, and a browser that switches accounts moves to the new user."""
    trimmed_user_agent = user_agent[:MAX_USER_AGENT_LENGTH] if user_agent else None
    subscription = db.scalars(
        select(PushSubscription).where(PushSubscription.endpoint == data.endpoint)
    ).first()
    if subscription is None:
        subscription = PushSubscription(
            user_id=user_id,
            endpoint=data.endpoint,
            p256dh=data.keys.p256dh,
            auth=data.keys.auth,
            user_agent=trimmed_user_agent,
        )
        db.add(subscription)
    else:
        subscription.user_id = user_id
        subscription.p256dh = data.keys.p256dh
        subscription.auth = data.keys.auth
        subscription.user_agent = trimmed_user_agent
    db.flush()
    return subscription


def remove_subscription(db: Session, *, user_id: uuid.UUID, endpoint: str) -> bool:
    """Delete the caller's own subscription for this endpoint. Never touches another user's."""
    result = db.execute(
        delete(PushSubscription).where(
            PushSubscription.endpoint == endpoint, PushSubscription.user_id == user_id
        )
    )
    db.flush()
    return bool(result.rowcount)  # type: ignore[attr-defined]


def list_subscriptions(db: Session, *, user_id: uuid.UUID) -> list[PushSubscription]:
    statement = (
        select(PushSubscription)
        .where(PushSubscription.user_id == user_id)
        .order_by(PushSubscription.created_at, PushSubscription.id)
    )
    return list(db.scalars(statement))
