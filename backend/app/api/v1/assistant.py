import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query

from app.api.deps import AssistantUser, CurrentUser, DbSession, get_llm_router
from app.core.time import utc_now
from app.llm.router import LLMRouter
from app.schemas.assistant import (
    AssistantMessageCreate,
    AssistantMessageList,
    AssistantMessageRead,
    AssistantReply,
    UndoResult,
)
from app.services import assistant_service

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.post("/message", response_model=AssistantReply)
async def send_message(
    db: DbSession,
    user: AssistantUser,
    data: AssistantMessageCreate,
    llm: Annotated[LLMRouter, Depends(get_llm_router)],
    idempotency_key: Annotated[str | None, Header(max_length=100)] = None,
) -> AssistantReply:
    return await assistant_service.handle_message(
        db,
        llm,
        user=user,
        text=data.text,
        channel=data.channel,
        idempotency_key=idempotency_key,
    )


@router.post("/undo/{action_id}", response_model=UndoResult)
def undo_action(db: DbSession, user: AssistantUser, action_id: uuid.UUID) -> UndoResult:
    reply = assistant_service.undo(db, user_id=user.id, action_id=action_id, now=utc_now())
    db.commit()
    return UndoResult(reply_text=reply)


@router.get("/messages", response_model=AssistantMessageList)
def list_messages(
    db: DbSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: str | None = None,
) -> AssistantMessageList:
    items, next_cursor = assistant_service.list_messages(
        db, user_id=user.id, limit=limit, cursor=cursor
    )
    return AssistantMessageList(
        items=[AssistantMessageRead.model_validate(item) for item in items],
        next_cursor=next_cursor,
    )
