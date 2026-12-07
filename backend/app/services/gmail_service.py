"""Connecting Gmail and keeping its tokens (FR-EMAIL-1, FR-EMAIL-2)."""

import contextlib
import json
import secrets
import uuid
from datetime import timedelta

import anyio.to_thread
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import DecryptionError, TokenCipher
from app.core.errors import AppError, ErrorCode
from app.core.time import utc_now
from app.models.integration_token import IntegrationToken
from app.services import activity_service, gmail_client
from app.services.gmail_client import GmailAuthError, GmailClient, GmailError, Tokens

PROVIDER = "gmail"
ENTITY_TYPE = "integration"
CONNECTED = "connected"
NEEDS_RECONNECT = "needs_reconnect"
STATE_LIFETIME_SECONDS = 600
EXPIRY_MARGIN = timedelta(minutes=2)


def find_token(db: Session, *, user_id: uuid.UUID) -> IntegrationToken | None:
    return db.scalars(
        select(IntegrationToken).where(
            IntegrationToken.user_id == user_id, IntegrationToken.provider == PROVIDER
        )
    ).first()


def build_state(cipher: TokenCipher, *, user_id: uuid.UUID) -> str:
    return cipher.encrypt(json.dumps({"user": str(user_id), "nonce": secrets.token_hex(8)}))


def read_state(cipher: TokenCipher, state: str) -> uuid.UUID:
    try:
        payload = cipher.decrypt(state, max_age_seconds=STATE_LIFETIME_SECONDS)
    except DecryptionError as exc:
        raise AppError(ErrorCode.UNAUTHENTICATED, "The connection link has expired") from exc
    return uuid.UUID(json.loads(payload)["user"])


def _store_access(token: IntegrationToken, cipher: TokenCipher, tokens: Tokens) -> None:
    token.access_token_enc = cipher.encrypt(tokens.access_token)
    token.expires_at = utc_now() + timedelta(seconds=tokens.expires_in)
    if tokens.refresh_token:
        token.refresh_token_enc = cipher.encrypt(tokens.refresh_token)


def _log(db: Session, *, user_id: uuid.UUID, action: str) -> None:
    activity_service.record(
        db,
        user_id=user_id,
        actor=activity_service.ACTOR_USER,
        action=action,
        entity_type=ENTITY_TYPE,
        details={"provider": PROVIDER},
    )


async def complete_connection(
    db: Session, client: GmailClient, cipher: TokenCipher, *, user_id: uuid.UUID, code: str
) -> None:
    try:
        tokens = await client.exchange_code(code)
    except GmailError as exc:
        raise AppError("GMAIL_FAILED", "Google refused the connection", status_code=502) from exc
    if tokens.refresh_token is None or gmail_client.SCOPE not in tokens.scopes.split():
        raise AppError("GMAIL_FAILED", "Gmail read access was not granted", status_code=502)

    def save() -> None:
        token = find_token(db, user_id=user_id)
        if token is None:
            token = IntegrationToken(user_id=user_id, provider=PROVIDER)
            db.add(token)
        token.scopes = tokens.scopes
        token.status = CONNECTED
        token.reconnect_notified_at = None
        _store_access(token, cipher, tokens)
        db.flush()
        _log(db, user_id=user_id, action="integration.connected")
        db.commit()

    await anyio.to_thread.run_sync(save)


def mark_needs_reconnect(db: Session, token: IntegrationToken) -> None:
    token.status = NEEDS_RECONNECT
    db.commit()


async def access_token(
    db: Session, client: GmailClient, cipher: TokenCipher, token: IntegrationToken
) -> str:
    """A working access token, refreshed if needed. Raises GmailAuthError after marking the
    connection needs_reconnect."""
    try:
        if token.expires_at > utc_now() + EXPIRY_MARGIN:
            return cipher.decrypt(token.access_token_enc)
        tokens = await client.refresh(cipher.decrypt(token.refresh_token_enc))
    except (GmailAuthError, DecryptionError) as exc:
        await anyio.to_thread.run_sync(mark_needs_reconnect, db, token)
        raise GmailAuthError("reconnect needed") from exc

    def save() -> None:
        _store_access(token, cipher, tokens)
        db.commit()

    await anyio.to_thread.run_sync(save)
    return tokens.access_token


async def disconnect(
    db: Session, client: GmailClient, cipher: TokenCipher, *, user_id: uuid.UUID
) -> None:
    """Delete the tokens at once, and ask Google to revoke them if it can be reached."""
    token = await anyio.to_thread.run_sync(lambda: find_token(db, user_id=user_id))
    if token is None:
        return
    # Our copy is deleted even if Google cannot be told.
    with contextlib.suppress(GmailError, DecryptionError):
        await client.revoke(cipher.decrypt(token.refresh_token_enc))

    def remove() -> None:
        db.delete(token)
        _log(db, user_id=user_id, action="integration.disconnected")
        db.commit()

    await anyio.to_thread.run_sync(remove)
