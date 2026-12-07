import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, Query, Response, UploadFile
from pydantic import AwareDatetime

from app.api.deps import CurrentUser, DbSession, FoodUser, get_llm_router
from app.llm.router import LLMRouter
from app.schemas.food import (
    FoodDaySummary,
    FoodLogCreate,
    FoodLogList,
    FoodLogRead,
    FoodLogUpdate,
    FoodPhotoResult,
)
from app.services import food_service, image_service

router = APIRouter(prefix="/food", tags=["food"])


@router.post("/photo", response_model=FoodPhotoResult)
async def upload_photo(
    db: DbSession,
    user: FoodUser,
    llm: Annotated[LLMRouter, Depends(get_llm_router)],
    image: Annotated[UploadFile, File()],
    note: Annotated[str | None, Form(max_length=500)] = None,
    eaten_at: Annotated[AwareDatetime | None, Form()] = None,
    idempotency_key: Annotated[str | None, Header(max_length=100)] = None,
) -> FoodPhotoResult:
    # One byte over the limit is enough to know the file is too big.
    data = await image.read(image_service.MAX_UPLOAD_BYTES + 1)
    return await food_service.log_photo(
        db,
        llm,
        user=user,
        data=data,
        note=note,
        eaten_at=eaten_at,
        idempotency_key=idempotency_key,
    )


@router.post("", response_model=FoodLogRead, status_code=201)
def create_entry(db: DbSession, user: CurrentUser, data: FoodLogCreate) -> FoodLogRead:
    log = food_service.create_manual(db, user_id=user.id, data=data)
    db.commit()
    return food_service.to_read(log)


@router.get("", response_model=FoodLogList)
def list_entries(
    db: DbSession,
    user: CurrentUser,
    date_: Annotated[date | None, Query(alias="date")] = None,
    from_: Annotated[date | None, Query(alias="from")] = None,
    to: date | None = None,
) -> FoodLogList:
    day = date_ or food_service.local_today(user)
    logs = food_service.list_logs(db, user=user, first=from_ or day, last=to or day)
    return FoodLogList(items=[food_service.to_read(log) for log in logs])


@router.get("/summary", response_model=FoodDaySummary)
def get_summary(
    db: DbSession,
    user: CurrentUser,
    date_: Annotated[date | None, Query(alias="date")] = None,
) -> FoodDaySummary:
    return food_service.day_summary(db, user=user, day=date_ or food_service.local_today(user))


@router.patch("/{log_id}", response_model=FoodLogRead)
def update_entry(
    db: DbSession, user: CurrentUser, log_id: uuid.UUID, data: FoodLogUpdate
) -> FoodLogRead:
    log = food_service.update_log(db, user_id=user.id, log_id=log_id, data=data)
    db.commit()
    return food_service.to_read(log)


@router.delete("/{log_id}", status_code=204)
def delete_entry(db: DbSession, user: CurrentUser, log_id: uuid.UUID) -> Response:
    food_service.delete_log(db, user_id=user.id, log_id=log_id)
    db.commit()
    return Response(status_code=204)
