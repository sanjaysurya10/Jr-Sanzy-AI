import uuid
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

# Only the push services browsers actually use. The server later POSTs to the endpoint, so
# an arbitrary URL from a client must never be accepted.
ALLOWED_PUSH_HOSTS = frozenset({"fcm.googleapis.com", "updates.push.services.mozilla.com"})
ALLOWED_PUSH_HOST_SUFFIXES = (
    ".push.apple.com",
    ".push.services.mozilla.com",
    ".notify.windows.com",
)
MAX_ENDPOINT_LENGTH = 2048


def is_allowed_push_endpoint(endpoint: str) -> bool:
    try:
        parts = urlsplit(endpoint)
        port = parts.port
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or parts.username or parts.password or port not in (None, 443):
        return False
    return host in ALLOWED_PUSH_HOSTS or host.endswith(ALLOWED_PUSH_HOST_SUFFIXES)


class PushKeys(BaseModel):
    model_config = ConfigDict(extra="forbid")

    p256dh: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{80,100}$")]
    auth: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{16,32}$")]


class PushSubscribeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    endpoint: Annotated[str, StringConstraints(max_length=MAX_ENDPOINT_LENGTH)]
    keys: PushKeys

    @field_validator("endpoint")
    @classmethod
    def endpoint_must_be_a_known_push_service(cls, value: str) -> str:
        if not is_allowed_push_endpoint(value):
            raise ValueError("endpoint is not a supported push service address")
        return value


class PushUnsubscribeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    endpoint: Annotated[str, StringConstraints(max_length=MAX_ENDPOINT_LENGTH)]


class PushSubscriptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID


class VapidPublicKeyRead(BaseModel):
    public_key: str


class PushTestResult(BaseModel):
    delivered: int
    failed: int
    removed: int
