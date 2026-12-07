import uuid

from fastapi import APIRouter, Response

from app.api.deps import CurrentUser, DbSession
from app.schemas.api_keys import ApiKeyCreate, ApiKeyCreated, ApiKeyList, ApiKeyRead
from app.services import api_key_service

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


@router.get("", response_model=ApiKeyList)
def list_api_keys(db: DbSession, user: CurrentUser) -> ApiKeyList:
    keys = api_key_service.list_keys(db, user_id=user.id)
    return ApiKeyList(items=[ApiKeyRead.model_validate(key) for key in keys])


@router.post("", response_model=ApiKeyCreated, status_code=201)
def create_api_key(db: DbSession, user: CurrentUser, data: ApiKeyCreate) -> ApiKeyCreated:
    api_key, raw_key = api_key_service.create_key(
        db, user_id=user.id, name=data.name, scopes=list(data.scopes)
    )
    db.commit()
    return ApiKeyCreated(**ApiKeyRead.model_validate(api_key).model_dump(), key=raw_key)


@router.delete("/{key_id}", status_code=204)
def revoke_api_key(db: DbSession, user: CurrentUser, key_id: uuid.UUID) -> Response:
    api_key_service.revoke_key(db, user_id=user.id, key_id=key_id)
    db.commit()
    return Response(status_code=204)
