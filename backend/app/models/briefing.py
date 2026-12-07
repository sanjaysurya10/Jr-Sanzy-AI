from datetime import date

from sqlalchemy import Boolean, CheckConstraint, Date, Index, Integer, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UserOwnedMixin, UUIDPrimaryKeyMixin


class Briefing(UUIDPrimaryKeyMixin, TimestampMixin, UserOwnedMixin, Base):
    """One current briefing per local day; replaced versions are kept (FR-BRIEF-4)."""

    __tablename__ = "briefings"
    __table_args__ = (
        CheckConstraint("source IN ('ai', 'fallback')", name="source_valid"),
        CheckConstraint("trigger IN ('wake', 'fallback_job', 'manual')", name="trigger_valid"),
    )

    local_date: Mapped[date] = mapped_column(Date)
    headline: Mapped[str] = mapped_column(Text)
    bullets: Mapped[list[str]] = mapped_column(JSONB)
    full_text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    trigger: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer)
    is_current: Mapped[bool] = mapped_column(Boolean)


Index(
    "uq_briefings_user_id_local_date_current",
    Briefing.user_id,
    Briefing.local_date,
    unique=True,
    postgresql_where=text("is_current"),
)
