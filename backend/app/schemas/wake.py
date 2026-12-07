from datetime import date, datetime
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict


class SignalType(StrEnum):
    SLEEP_FOCUS_ON = "sleep_focus_on"
    SLEEP_FOCUS_OFF = "sleep_focus_off"
    ALARM_STOPPED = "alarm_stopped"
    MANUAL = "manual"
    LAPTOP_LOGON = "laptop_logon"
    LAPTOP_UNLOCK = "laptop_unlock"


class WakeStatus(StrEnum):
    SLEEP = "sleep"
    TENTATIVE = "tentative"
    CONFIRMED = "confirmed"
    IGNORED = "ignored"


class WakeSignal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signal_type: SignalType
    occurred_at: AwareDatetime | None = None
    include_greeting: bool = False


class WakeResult(BaseModel):
    """The last four fields are filled only when include_greeting is true (FR-DESK-2)."""

    status: WakeStatus
    reason: str
    should_speak: bool = False
    greeting_text: str | None = None
    briefing_headline: str | None = None
    dashboard_url: str | None = None


class WakeEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    signal_type: SignalType
    occurred_at: datetime
    local_date: date
    status: WakeStatus
    reason: str


class WakeEventList(BaseModel):
    items: list[WakeEventRead]
    typical_wake_time: str | None
