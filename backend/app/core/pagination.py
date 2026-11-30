"""Opaque cursors for list endpoints (PRD 6.1): `?limit=` and `?cursor=`."""

import base64
import binascii
import json

from app.core.errors import AppError, ErrorCode


def encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"offset": offset}).encode()).decode()


def decode_cursor(cursor: str | None) -> int:
    if cursor is None:
        return 0
    try:
        offset = json.loads(base64.urlsafe_b64decode(cursor.encode()))["offset"]
    except (binascii.Error, ValueError, KeyError, TypeError) as exc:
        raise AppError(ErrorCode.VALIDATION_ERROR, "Invalid cursor") from exc
    if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
        raise AppError(ErrorCode.VALIDATION_ERROR, "Invalid cursor")
    return offset
