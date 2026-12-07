import uuid
from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints


class MeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str | None
    display_name: str | None
    timezone: str


def _known_timezone(value: str) -> str:
    if value not in available_timezones():
        raise ValueError("Unknown time zone")
    return value


class MeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)] | None
    ) = None
    timezone: Annotated[str, AfterValidator(_known_timezone)] | None = None


class AccountDelete(BaseModel):
    """The word has to be typed (FR-SET-10)."""

    model_config = ConfigDict(extra="forbid")

    confirm: Literal["DELETE"]
