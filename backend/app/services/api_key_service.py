"""API keys for Shortcuts (FR-AUTH-5, FR-AUTH-6). Only the SHA-256 hash is stored."""

import hashlib
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, ErrorCode
from app.core.time import utc_now
from app.models.api_key import ApiKey
from app.models.user import User
from app.services import activity_service

KEY_MARKER = "jrs_live_"
PREFIX_LENGTH = 8
ENTITY_TYPE = "api_key"


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode()).hexdigest()


def create_key(
    db: Session, *, user_id: uuid.UUID, name: str, scopes: list[str]
) -> tuple[ApiKey, str]:
    """Returns the row and the full key. The full key cannot be recovered later."""
    secret = secrets.token_urlsafe(32)
    raw_key = f"{KEY_MARKER}{secret}"
    # The prefix comes from the random part: the marker is the same on every key.
    api_key = ApiKey(
        user_id=user_id,
        name=name,
        key_prefix=secret[:PREFIX_LENGTH],
        key_hash=hash_key(raw_key),
        scopes=scopes,
    )
    db.add(api_key)
    db.flush()
    activity_service.record(
        db,
        user_id=user_id,
        actor=activity_service.ACTOR_USER,
        action="api_key.created",
        entity_type=ENTITY_TYPE,
        entity_id=api_key.id,
        details={"name": name, "scopes": scopes},
    )
    return api_key, raw_key


def list_keys(db: Session, *, user_id: uuid.UUID) -> list[ApiKey]:
    statement = (
        select(ApiKey)
        .where(ApiKey.user_id == user_id, ApiKey.revoked_at.is_(None))
        .order_by(ApiKey.created_at.desc())
    )
    return list(db.scalars(statement))


def revoke_key(db: Session, *, user_id: uuid.UUID, key_id: uuid.UUID) -> None:
    api_key = db.scalars(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.user_id == user_id)
    ).first()
    if api_key is None:
        raise AppError("API_KEY_NOT_FOUND", "API key not found", status_code=404)
    if api_key.revoked_at is not None:
        return
    api_key.revoked_at = utc_now()
    activity_service.record(
        db,
        user_id=user_id,
        actor=activity_service.ACTOR_USER,
        action="api_key.revoked",
        entity_type=ENTITY_TYPE,
        entity_id=api_key.id,
        details={"name": api_key.name},
    )
    db.flush()


def authenticate(db: Session, *, raw_key: str, scope: str) -> tuple[User, uuid.UUID]:
    api_key = db.scalars(
        select(ApiKey).where(ApiKey.key_hash == hash_key(raw_key), ApiKey.revoked_at.is_(None))
    ).first()
    if api_key is None or scope not in api_key.scopes:
        raise AppError(ErrorCode.UNAUTHENTICATED, "Invalid API key")
    api_key.last_used_at = utc_now()
    return db.get_one(User, api_key.user_id), api_key.id
