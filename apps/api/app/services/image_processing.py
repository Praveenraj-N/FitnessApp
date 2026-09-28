"""Upload validation and re-encoding for user images (docs/SECURITY.md §5).

Every image is decoded and re-encoded as a fresh JPEG: this strips EXIF (including GPS
location), fixes orientation, and neutralises files that only pretend to be images.
"""

import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from app.core.errors import AppError

register_heif_opener()
Image.MAX_IMAGE_PIXELS = 40_000_000  # anything larger is refused (decompression bombs)

FULL_MAX_SIDE = 2048
THUMB_MAX_SIDE = 480


@dataclass(frozen=True)
class ProcessedImage:
    full: bytes
    thumbnail: bytes
    width: int
    height: int
    content_type: str = "image/jpeg"


def _invalid(message: str = "Upload a JPEG, PNG, WebP or HEIC photo.") -> AppError:
    return AppError("INVALID_FILE", message, 400)


def sniff(data: bytes) -> str | None:
    """Identifies the real format from the first bytes; the filename and header are ignored."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[4:8] == b"ftyp" and data[8:12] in (
        b"heic",
        b"heix",
        b"hevc",
        b"heim",
        b"mif1",
        b"msf1",
    ):
        return "heic"
    return None


def _encode(image: Image.Image, max_side: int, quality: int) -> bytes:
    copy = image.copy()
    copy.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    copy.save(out, format="JPEG", quality=quality, optimize=True, progressive=True)
    return out.getvalue()


def process_image(data: bytes, max_side: int = FULL_MAX_SIDE) -> ProcessedImage:
    if sniff(data) is None:
        raise _invalid()
    try:
        with Image.open(io.BytesIO(data)) as source:
            source.load()
            image = ImageOps.exif_transpose(source) or source
            image = image.convert("RGB")
    except Image.DecompressionBombError as exc:
        raise _invalid("This image is too large. Use a photo under 40 megapixels.") from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise _invalid("This file couldn't be read as an image.") from exc

    full = _encode(image, max_side, 85)
    thumbnail = _encode(image, THUMB_MAX_SIDE, 80)
    with Image.open(io.BytesIO(full)) as encoded:
        width, height = encoded.size
    return ProcessedImage(full=full, thumbnail=thumbnail, width=width, height=height)
