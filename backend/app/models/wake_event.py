from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UserOwnedMixin, UUIDPrimaryKeyMixin


class WakeEvent(UUIDPrimaryKeyMixin, TimestampMixin, UserOwnedMixin, Base):
    __tablename__ = "wake_events"
    __table_args__ = (
        CheckConstraint(
            "status IN ('sleep', 'tentative', 'confirmed', 'ignored')", name="status_valid"
        ),
    )

    signal_type: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    local_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    greeting_spoken: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


Index("ix_wake_events_user_id_local_date", WakeEvent.user_id, WakeEvent.local_date)
