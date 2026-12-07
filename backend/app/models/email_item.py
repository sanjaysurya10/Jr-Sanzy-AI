import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UserOwnedMixin, UUIDPrimaryKeyMixin


class EmailItem(UUIDPrimaryKeyMixin, TimestampMixin, UserOwnedMixin, Base):
    """Sender, subject and snippet only; the body is never fetched (FR-EMAIL-5)."""

    __tablename__ = "email_items"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "gmail_message_id", name="uq_email_items_user_id_gmail_message_id"
        ),
        CheckConstraint(
            "triage_status IN ('unscored', 'scored', 'failed')", name="triage_status_valid"
        ),
        CheckConstraint("user_label IN ('approved', 'rejected')", name="user_label_valid"),
    )

    gmail_message_id: Mapped[str] = mapped_column(Text)
    thread_id: Mapped[str] = mapped_column(Text)
    sender: Mapped[str] = mapped_column(Text)
    subject: Mapped[str] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    snippet: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)
    relevance: Mapped[int] = mapped_column(Integer)
    reasons: Mapped[list[str]] = mapped_column(JSONB)
    triage_status: Mapped[str] = mapped_column(Text)
    user_label: Mapped[str | None] = mapped_column(Text)
    decision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("decisions.id", ondelete="SET NULL")
    )
