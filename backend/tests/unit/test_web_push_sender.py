import base64
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import WebPushException
from requests import ConnectionError as RequestsConnectionError

from app.core.config import Settings
from app.services import notification_service
from app.services.notification_service import PushDeliveryError, build_web_push_sender
from tests.support import generate_vapid_keys

SUBJECT = "https://example.test"
DAY_IN_SECONDS = 24 * 60 * 60


def make_settings(public_key: str = "pub", private_key: str = "priv") -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg://u:p@localhost/db",
        supabase_url="https://example.supabase.co",
        vapid_public_key=public_key,
        vapid_private_key=private_key,
        vapid_subject=SUBJECT,
    )


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make_browser_subscription(endpoint: str) -> dict[str, Any]:
    """What a browser would send: its own P-256 public key and a 16 byte auth secret."""
    browser_key = ec.generate_private_key(ec.SECP256R1())
    public_raw = browser_key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return {
        "endpoint": endpoint,
        "keys": {"p256dh": b64url(public_raw), "auth": b64url(os.urandom(16))},
    }


class CapturingPushService:
    """A tiny local stand-in for a browser vendor's push service."""

    def __init__(self, status: int = 201) -> None:
        self.requests: list[dict[str, Any]] = []
        captured = self.requests

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", 0))
                captured.append({"headers": dict(self.headers), "body": self.rfile.read(length)})
                self.send_response(status)
                self.end_headers()

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self._server = HTTPServer(("127.0.0.1", 0), Handler)
        self.origin = f"http://127.0.0.1:{self._server.server_port}"
        self.endpoint = f"{self.origin}/push/abc"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> "CapturingPushService":
        self._thread.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self._server.shutdown()
        self._server.server_close()


def test_a_real_push_is_encrypted_and_signed_with_the_apps_vapid_key() -> None:
    public_key, private_key = generate_vapid_keys()
    sender = build_web_push_sender(make_settings(public_key, private_key))

    with CapturingPushService() as push_service:
        sender(make_browser_subscription(push_service.endpoint), '{"title": "Hello"}')

    assert len(push_service.requests) == 1
    request = push_service.requests[0]
    headers = {name.lower(): value for name, value in request["headers"].items()}
    assert headers["content-encoding"] == "aes128gcm"
    assert headers["ttl"] == str(DAY_IN_SECONDS)
    assert len(request["body"]) > 0
    assert b"Hello" not in request["body"]  # the payload is encrypted

    scheme, _, parameters = headers["authorization"].partition(" ")
    assert scheme.lower() == "vapid"
    fields = dict(part.split("=", 1) for part in parameters.split(","))
    assert fields["k"] == public_key  # the browser checks this matches its subscription key

    verification_key = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), b64url_decode(public_key)
    )
    claims = jwt.decode(
        fields["t"], verification_key, algorithms=["ES256"], audience=push_service.origin
    )
    assert claims["sub"] == SUBJECT
    assert claims["exp"] > 0


@pytest.mark.parametrize("status", [404, 410, 500, 429])
def test_push_service_errors_become_delivery_errors_with_their_status(status: int) -> None:
    public_key, private_key = generate_vapid_keys()
    sender = build_web_push_sender(make_settings(public_key, private_key))

    with (
        CapturingPushService(status=status) as push_service,
        pytest.raises(PushDeliveryError) as error,
    ):
        sender(make_browser_subscription(push_service.endpoint), "{}")

    assert error.value.status_code == status


def test_an_unreachable_push_service_is_a_delivery_error_without_a_status() -> None:
    public_key, private_key = generate_vapid_keys()
    sender = build_web_push_sender(make_settings(public_key, private_key))

    with pytest.raises(PushDeliveryError) as error:
        sender(make_browser_subscription("http://127.0.0.1:1/push/abc"), "{}")

    assert error.value.status_code is None


def test_library_errors_are_translated(monkeypatch: pytest.MonkeyPatch) -> None:
    subscription = {"endpoint": "https://fcm.googleapis.com/x", "keys": {}}
    sender = build_web_push_sender(make_settings())

    def failing_without_response(**kwargs: Any) -> None:
        raise WebPushException("bad subscription")

    def failing_with_connection_error(**kwargs: Any) -> None:
        raise RequestsConnectionError("down")

    def failing_with_status(**kwargs: Any) -> None:
        raise WebPushException("gone", response=SimpleNamespace(status_code=410))

    monkeypatch.setattr(notification_service, "webpush", failing_without_response)
    with pytest.raises(PushDeliveryError) as no_response:
        sender(subscription, "{}")
    assert no_response.value.status_code is None

    monkeypatch.setattr(notification_service, "webpush", failing_with_connection_error)
    with pytest.raises(PushDeliveryError) as connection_error:
        sender(subscription, "{}")
    assert connection_error.value.status_code is None

    monkeypatch.setattr(notification_service, "webpush", failing_with_status)
    with pytest.raises(PushDeliveryError) as gone:
        sender(subscription, "{}")
    assert gone.value.status_code == 410


def test_each_send_gets_a_fresh_claims_dict(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[dict[str, Any]] = []

    def capture(**kwargs: Any) -> None:
        kwargs["vapid_claims"]["aud"] = "added by the library"
        seen.append(kwargs["vapid_claims"])

    monkeypatch.setattr(notification_service, "webpush", capture)
    sender = build_web_push_sender(make_settings())
    subscription = {"endpoint": "https://fcm.googleapis.com/x", "keys": {}}

    sender(subscription, "{}")
    sender(subscription, "{}")

    assert seen[0] is not seen[1]
    assert seen[0] == {"sub": SUBJECT, "aud": "added by the library"}
