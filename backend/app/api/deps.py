import hmac
from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.crypto import TokenCipher
from app.core.errors import AppError, ErrorCode
from app.core.rate_limit import RateLimiter
from app.core.security import TokenVerifier
from app.llm.router import LLMRouter
from app.models.user import User
from app.services import api_key_service, user_service
from app.services.gmail_client import GmailClient
from app.services.notification_service import NotificationService

_bearer_scheme = HTTPBearer(auto_error=False)
_api_key_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)


def get_db(request: Request) -> Iterator[Session]:
    """One session per request. Endpoints that change data commit explicitly."""
    session: Session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


def get_token_verifier(request: Request) -> TokenVerifier:
    verifier: TokenVerifier = request.app.state.token_verifier
    return verifier


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_notification_service(request: Request) -> NotificationService:
    service: NotificationService = request.app.state.notification_service
    return service


def get_llm_router(request: Request) -> LLMRouter:
    router: LLMRouter = request.app.state.llm_router
    return router


DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
LlmRouterDep = Annotated[LLMRouter, Depends(get_llm_router)]


def _require_gmail(settings: Settings) -> None:
    if not settings.gmail_configured:
        raise AppError("GMAIL_NOT_CONFIGURED", "Gmail is not set up on the server", status_code=503)


def get_gmail_client(settings: AppSettings) -> GmailClient:
    _require_gmail(settings)
    return GmailClient(
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        redirect_uri=settings.google_redirect_uri,
    )


def get_token_cipher(settings: AppSettings) -> TokenCipher:
    _require_gmail(settings)
    return TokenCipher(settings.token_encryption_key)


Gmail = Annotated[GmailClient, Depends(get_gmail_client)]
TokenCipherDep = Annotated[TokenCipher, Depends(get_token_cipher)]


def require_job_secret(settings: AppSettings, x_job_secret: Annotated[str, Header()] = "") -> None:
    """FR-AUTH-7. With no secret configured, every job call is refused."""
    expected = settings.job_secret.encode()
    if not expected or not hmac.compare_digest(x_job_secret.encode(), expected):
        raise AppError(ErrorCode.UNAUTHENTICATED, "Invalid job secret")


def get_current_user(
    db: DbSession,
    verifier: Annotated[TokenVerifier, Depends(get_token_verifier)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> User:
    """Verify the bearer token and return its user, creating the row on first sight.

    The user always comes from the verified token, never from the request body (SEC-3).
    """
    if credentials is None:
        raise AppError(ErrorCode.UNAUTHENTICATED, "Missing bearer token")
    claims = verifier.verify(credentials.credentials)
    email = claims.get("email")
    user = user_service.get_or_create_user(
        db, auth_user_id=claims["sub"], email=email if isinstance(email, str) else None
    )
    db.commit()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def _key_or_user(scope: str) -> Callable[..., User]:
    """An API key with this scope (Shortcuts), or the signed-in user."""

    def dependency(
        request: Request,
        db: DbSession,
        verifier: Annotated[TokenVerifier, Depends(get_token_verifier)],
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
        api_key: Annotated[str | None, Depends(_api_key_scheme)],
    ) -> User:
        if api_key is None:
            return get_current_user(db, verifier, credentials)
        user, key_id = api_key_service.authenticate(db, raw_key=api_key, scope=scope)
        db.commit()
        limiter: RateLimiter = request.app.state.rate_limiter
        if not limiter.allow(str(key_id)):
            raise AppError(ErrorCode.RATE_LIMITED, "Too many requests; wait a minute")
        return user

    return dependency


AssistantUser = Annotated[User, Depends(_key_or_user("assistant:write"))]
FoodUser = Annotated[User, Depends(_key_or_user("food:write"))]
WakeUser = Annotated[User, Depends(_key_or_user("wake:write"))]
