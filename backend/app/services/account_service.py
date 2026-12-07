"""The user's profile, a copy of their data, and deleting it (FR-SET-1, 9, 10)."""

import uuid
from typing import Any

import anyio.to_thread
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import TokenCipher
from app.db.base import Base
from app.models.user import User
from app.schemas.me import MeUpdate
from app.services import activity_service, gmail_service
from app.services.gmail_client import GmailClient

# Credentials are not "your data": exporting them would only create a copy to leak.
EXCLUDED_TABLES = {"integration_tokens", "idempotency_keys"}
EXCLUDED_COLUMNS = {"key_hash", "p256dh", "auth", "endpoint"}


def update_profile(db: Session, *, user: User, data: MeUpdate) -> User:
    changed = sorted(data.model_dump(exclude_unset=True, exclude_none=True))
    for name in changed:
        setattr(user, name, getattr(data, name))
    if changed:
        activity_service.record(
            db,
            user_id=user.id,
            actor=activity_service.ACTOR_USER,
            action="profile.updated",
            details={"fields": changed},
        )
    db.flush()
    return user


def export_data(db: Session, *, user: User) -> dict[str, Any]:
    export: dict[str, Any] = {
        "profile": {
            "email": user.email,
            "display_name": user.display_name,
            "timezone": user.timezone,
        }
    }
    for table in Base.metadata.sorted_tables:
        if table.name in EXCLUDED_TABLES or "user_id" not in table.columns:
            continue
        columns = [column for column in table.columns if column.name not in EXCLUDED_COLUMNS]
        rows = db.execute(select(*columns).where(table.c.user_id == user.id)).mappings()
        export[table.name] = [dict(row) for row in rows]
    encoded: dict[str, Any] = jsonable_encoder(export)
    return encoded


async def delete_account(
    db: Session,
    *,
    user_id: uuid.UUID,
    gmail: GmailClient | None,
    cipher: TokenCipher | None,
) -> None:
    """Revoke Gmail at Google first, then delete the user; every table cascades."""
    if gmail is not None and cipher is not None:
        await gmail_service.disconnect(db, gmail, cipher, user_id=user_id)

    def remove() -> None:
        db.delete(db.get_one(User, user_id))
        db.flush()

    await anyio.to_thread.run_sync(remove)
