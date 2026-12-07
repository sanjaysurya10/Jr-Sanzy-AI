from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Float, Index, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UserOwnedMixin, UUIDPrimaryKeyMixin


class FoodSource(StrEnum):
    PHOTO = "photo"
    MANUAL = "manual"
    VOICE = "voice"


class FoodLog(UUIDPrimaryKeyMixin, TimestampMixin, UserOwnedMixin, Base):
    """One meal. The photo itself is never stored, only its hash (FR-FOOD-4, FR-IDEM-2)."""

    __tablename__ = "food_logs"
    __table_args__ = (
        CheckConstraint("source IN ('photo', 'manual', 'voice')", name="source_valid"),
    )

    eaten_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    calories_kcal: Mapped[float] = mapped_column(Float)
    protein_g: Mapped[float] = mapped_column(Float)
    carbs_g: Mapped[float] = mapped_column(Float)
    fat_g: Mapped[float] = mapped_column(Float)
    image_sha256: Mapped[str | None] = mapped_column(Text)


Index("ix_food_logs_user_id_eaten_at", FoodLog.user_id, FoodLog.eaten_at.desc())
Index(
    "ix_food_logs_user_id_image_sha256_created_at",
    FoodLog.user_id,
    FoodLog.image_sha256,
    FoodLog.created_at,
)
