from typing import Annotated

from fastapi import APIRouter, Query, Response
from fastapi.responses import RedirectResponse

from app.api.deps import AppSettings, CurrentUser, DbSession, Gmail, LlmRouterDep, TokenCipherDep
from app.core.errors import AppError
from app.models.user import User
from app.schemas.email import (
    EmailCategory,
    EmailItemList,
    EmailItemRead,
    GmailConnect,
    GmailStatus,
    SyncResult,
)
from app.services import email_sync_service, gmail_service
from app.services.gmail_client import GmailError

router = APIRouter(tags=["email"])


@router.get("/integrations/gmail", response_model=GmailStatus)
def gmail_status(db: DbSession, user: CurrentUser, settings: AppSettings) -> GmailStatus:
    token = gmail_service.find_token(db, user_id=user.id)
    if token is None:
        return GmailStatus(status="disconnected" if settings.gmail_configured else "not_configured")
    return GmailStatus.model_validate({"status": token.status, "last_sync_at": token.last_sync_at})


@router.get("/integrations/gmail/connect", response_model=GmailConnect)
def connect(user: CurrentUser, client: Gmail, cipher: TokenCipherDep) -> GmailConnect:
    state = gmail_service.build_state(cipher, user_id=user.id)
    return GmailConnect(url=client.authorization_url(state))


@router.get("/integrations/gmail/callback", include_in_schema=False)
async def callback(
    db: DbSession,
    client: Gmail,
    cipher: TokenCipherDep,
    settings: AppSettings,
    state: str,
    code: str | None = None,
) -> RedirectResponse:
    """Google sends the browser here. The signed state says who asked."""
    outcome = "failed"
    try:
        user_id = gmail_service.read_state(cipher, state)
        if code and db.get(User, user_id):
            await gmail_service.complete_connection(db, client, cipher, user_id=user_id, code=code)
            outcome = "connected"
    except AppError:
        pass
    return RedirectResponse(f"{settings.app_url.rstrip('/')}/settings?gmail={outcome}")


@router.delete("/integrations/gmail", status_code=204)
async def disconnect(
    db: DbSession, user: CurrentUser, client: Gmail, cipher: TokenCipherDep
) -> Response:
    await gmail_service.disconnect(db, client, cipher, user_id=user.id)
    return Response(status_code=204)


@router.get("/email/items", response_model=EmailItemList)
def list_items(
    db: DbSession,
    user: CurrentUser,
    category: EmailCategory | None = None,
    min_relevance: Annotated[int, Query(ge=0, le=100)] = 0,
    status: str | None = None,
) -> EmailItemList:
    items = email_sync_service.list_items(
        db, user_id=user.id, category=category, min_relevance=min_relevance, status=status
    )
    return EmailItemList(items=[EmailItemRead.model_validate(item) for item in items])


@router.post("/email/sync", response_model=SyncResult)
async def sync(
    db: DbSession,
    user: CurrentUser,
    client: Gmail,
    cipher: TokenCipherDep,
    llm: LlmRouterDep,
) -> SyncResult:
    try:
        return await email_sync_service.sync_user(db, client, cipher, llm, user=user)
    except GmailError as exc:
        raise AppError("GMAIL_FAILED", "Gmail could not be read", status_code=502) from exc
