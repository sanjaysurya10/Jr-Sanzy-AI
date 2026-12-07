from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UserOwnedMixin, UUIDPrimaryKeyMixin


class IntegrationToken(UUIDPrimaryKeyMixin, TimestampMixin, UserOwnedMixin, Base):
    """OAuth tokens, always encrypted. Disconnecting deletes the row."""

    __tablename__ = "integration_tokens"
    __table_args__ = (
        UniqueConstraint("user_id", "provider", name="uq_integration_tokens_user_id_provider"),
        CheckConstraint("status IN ('connected', 'needs_reconnect')", name="status_valid"),
    )

    provider: Mapped[str] = mapped_column(Text)
    access_token_enc: Mapped[str] = mapped_column(Text)
    refresh_token_enc: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    scopes: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reconnect_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decisions_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
