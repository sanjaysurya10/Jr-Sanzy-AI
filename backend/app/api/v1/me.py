from typing import Any

from fastapi import APIRouter

from app.api.deps import AppSettings, CurrentUser, DbSession, get_gmail_client, get_token_cipher
from app.models.user import User
from app.schemas.me import AccountDelete, MeRead, MeUpdate
from app.services import account_service

router = APIRouter(tags=["me"])


@router.get("/me", response_model=MeRead)
def get_me(user: CurrentUser) -> User:
    return user


@router.patch("/me", response_model=MeRead)
def update_me(db: DbSession, user: CurrentUser, data: MeUpdate) -> User:
    result = account_service.update_profile(db, user=user, data=data)
    db.commit()
    return result


@router.get("/me/export")
def export_me(db: DbSession, user: CurrentUser) -> dict[str, Any]:
    return account_service.export_data(db, user=user)


@router.delete("/me", status_code=204)
async def delete_me(
    db: DbSession, user: CurrentUser, data: AccountDelete, settings: AppSettings
) -> None:
    has_gmail = settings.gmail_configured
    await account_service.delete_account(
        db,
        user_id=user.id,
        gmail=get_gmail_client(settings) if has_gmail else None,
        cipher=get_token_cipher(settings) if has_gmail else None,
    )
    db.commit()
