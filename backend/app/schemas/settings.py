from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class SettingsRead(BaseModel):
    """Nutrition targets (FR-SET-2). Later phases add their own settings here."""

    model_config = ConfigDict(from_attributes=True)

    calorie_target: int | None
    protein_target_g: int | None


class SettingsUpdate(BaseModel):
    """Only the fields sent are changed; null clears a target."""

    model_config = ConfigDict(extra="forbid")

    calorie_target: Annotated[int, Field(ge=500, le=10000)] | None = None
    protein_target_g: Annotated[int, Field(ge=10, le=500)] | None = None
