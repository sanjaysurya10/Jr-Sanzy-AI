import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Float, Index, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UserOwnedMixin, UUIDPrimaryKeyMixin


class MessageChannel(StrEnum):
    SIRI = "siri"
    PWA_MIC = "pwa_mic"
    TEXT = "text"


class AssistantMessage(UUIDPrimaryKeyMixin, TimestampMixin, UserOwnedMixin, Base):
    """One thing said to the assistant and its reply. reply_text is null while in progress."""

    __tablename__ = "assistant_messages"
    __table_args__ = (
        CheckConstraint("channel IN ('siri', 'pwa_mic', 'text')", name="channel_valid"),
    )

    text: Mapped[str] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(Text)
    intent: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float)
    reply_text: Mapped[str | None] = mapped_column(Text)
    reply_detail: Mapped[str | None] = mapped_column(Text)
    action_type: Mapped[str | None] = mapped_column(Text)
    action_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, unique=True)
    target_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


Index(
    "ix_assistant_messages_user_id_created_at",
    AssistantMessage.user_id,
    AssistantMessage.created_at.desc(),
)
