import json

import pytest

from app.schemas.push import is_allowed_push_endpoint
from app.services.notification_service import Notification, NotificationKind, SendResult


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com/fcm/send/abc123",
        "https://updates.push.services.mozilla.com/wpush/v2/abc",
        "https://web.push.apple.com/QGxyz",
        "https://eu.push.apple.com/abc",
        "https://db5p.notify.windows.com/?token=abc",
        "https://FCM.googleapis.com/fcm/send/abc",
        "https://fcm.googleapis.com:443/fcm/send/abc",
    ],
)
def test_known_push_services_are_allowed(endpoint: str) -> None:
    assert is_allowed_push_endpoint(endpoint) is True


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",  # not https
        "https://evil.example/fcm/send/abc",
        "https://fcm.googleapis.com.evil.example/x",  # look-alike host
        "https://evilpush.apple.com.example/x",
        "https://notpush.apple.com/x",  # suffix must start at a dot
        "https://fcm.googleapis.com@evil.example/x",  # userinfo trick
        "https://user:pass@fcm.googleapis.com/x",
        "https://fcm.googleapis.com:8443/x",
        "https://127.0.0.1/x",
        "https://localhost/x",
        "https://169.254.169.254/latest/meta-data",
        "ftp://fcm.googleapis.com/x",
        "fcm.googleapis.com/fcm/send/abc",
        "",
        "https://",
        "javascript:alert(1)",
    ],
)
def test_everything_else_is_rejected(endpoint: str) -> None:
    assert is_allowed_push_endpoint(endpoint) is False


def test_malformed_port_is_rejected_not_raised() -> None:
    assert is_allowed_push_endpoint("https://fcm.googleapis.com:notaport/x") is False


def test_notification_payload_carries_kind_title_body_and_url() -> None:
    notification = Notification(
        kind=NotificationKind.BRIEFING_READY, title="Morning", body="Two tasks due", url="/"
    )

    assert json.loads(notification.to_payload()) == {
        "kind": "briefing_ready",
        "title": "Morning",
        "body": "Two tasks due",
        "url": "/",
    }


@pytest.mark.parametrize("bad_url", ["https://evil.example", "//evil.example", "tasks", ""])
def test_notification_url_must_be_an_in_app_path(bad_url: str) -> None:
    with pytest.raises(ValueError, match="inside the app"):
        Notification(kind=NotificationKind.TEST, title="t", body="b", url=bad_url)


def test_send_results_add_up() -> None:
    total = SendResult(delivered=1, failed=2, removed=3) + SendResult(delivered=4)

    assert total == SendResult(delivered=5, failed=2, removed=3)
