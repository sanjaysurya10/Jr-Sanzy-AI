"""Check an uploaded photo and shrink it before it goes to the model (FR-FOOD-2)."""

import io

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from app.core.errors import AppError, ErrorCode

register_heif_opener()

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_SIDE_PX = 1024
ALLOWED_FORMATS = ("JPEG", "PNG", "HEIF")
INVALID_MESSAGE = "Send a JPEG, PNG or HEIC photo of at most 5 MB"


def to_model_jpeg(data: bytes) -> bytes:
    """A JPEG no larger than 1024 px a side, without the original metadata (location etc.)."""
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise AppError(ErrorCode.VALIDATION_ERROR, INVALID_MESSAGE)
    try:
        with Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise AppError(ErrorCode.VALIDATION_ERROR, INVALID_MESSAGE) from exc
    image.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=85)
    return output.getvalue()
