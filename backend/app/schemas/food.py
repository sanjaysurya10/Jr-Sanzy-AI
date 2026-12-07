import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from app.models.food_log import FoodSource

ItemName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Amount = Annotated[float, Field(ge=0, le=20000, allow_inf_nan=False)]


class FoodItem(BaseModel):
    name: ItemName
    estimated_quantity_g: Amount = 0
    calories_kcal: Amount
    protein_g: Amount = 0
    carbs_g: Amount = 0
    fat_g: Amount = 0
    confidence: float = Field(default=1, ge=0, le=1)


class Totals(BaseModel):
    calories_kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float


class FoodEstimate(BaseModel):
    """What the model returns (FR-FOOD-3). Totals are recomputed from the items."""

    items: list[FoodItem] = Field(max_length=30)
    totals: Totals | None = None
    notes: str | None = None


Items = Annotated[list[FoodItem], Field(min_length=1, max_length=30)]


class FoodLogCreate(BaseModel):
    """A manual entry (FR-FOOD-7)."""

    model_config = ConfigDict(extra="forbid")

    items: Items
    note: Note | None = None
    eaten_at: AwareDatetime | None = None


class FoodLogUpdate(BaseModel):
    """Only the fields sent are changed."""

    model_config = ConfigDict(extra="forbid")

    items: Items | None = None
    note: Note | None = None
    eaten_at: AwareDatetime | None = None


class FoodLogRead(BaseModel):
    id: uuid.UUID
    eaten_at: datetime
    source: FoodSource
    note: str | None
    items: list[FoodItem]
    totals: Totals


class FoodPhotoResult(BaseModel):
    """`id` is null when no food could be seen, and nothing was saved."""

    id: uuid.UUID | None
    eaten_at: datetime | None
    items: list[FoodItem]
    totals: Totals | None
    summary_text: str


class FoodLogList(BaseModel):
    items: list[FoodLogRead]


class FoodDaySummary(BaseModel):
    date: date
    totals: Totals
    calorie_target: int | None
    protein_target_g: int | None
