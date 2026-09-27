import io
from datetime import date, timedelta

import boto3
import pytest
from moto import mock_aws
from PIL import Image

from app.core.errors import AppError
from app.integrations.storage.adapters import LocalStorage, S3Storage
from app.services import progress_math
from app.services.image_processing import process_image, sniff

TODAY = date(2026, 9, 30)


def jpeg(width: int = 800, height: int = 600, exif: bytes | None = None) -> bytes:
    out = io.BytesIO()
    image = Image.new("RGB", (width, height), (200, 120, 40))
    image.save(out, format="JPEG", exif=exif or b"")
    return out.getvalue()


# --- Weight trend -----------------------------------------------------------------------------


def test_moving_average_uses_trailing_seven_days() -> None:
    points = [
        (TODAY - timedelta(days=d), w) for d, w in [(9, 72.0), (6, 71.0), (3, 70.0), (0, 69.0)]
    ]
    trended = {d: t for d, _, t in progress_math.moving_average(points)}
    assert trended[TODAY - timedelta(days=9)] == 72.0
    assert trended[TODAY - timedelta(days=3)] == 71.0  # days 9, 6 and 3 fall in the 7-day window
    assert trended[TODAY] == 70.0  # days 6, 3 and 0


def test_weekly_rate_from_steady_loss() -> None:
    # 0.5 kg lost per week, logged every other day for four weeks.
    trend = [(TODAY - timedelta(days=d), 70 + d * 0.5 / 7) for d in range(28, -1, -2)]
    assert progress_math.weekly_rate(trend, TODAY) == pytest.approx(-0.5, abs=0.01)


def test_weekly_rate_needs_a_week_of_data() -> None:
    assert progress_math.weekly_rate([(TODAY, 70.0)], TODAY) is None
    assert (
        progress_math.weekly_rate([(TODAY - timedelta(days=3), 70.0), (TODAY, 69.8)], TODAY) is None
    )


# --- Image validation -------------------------------------------------------------------------


def test_sniff_uses_content_not_names() -> None:
    assert sniff(jpeg()) == "jpeg"
    assert sniff(b"<html><script>alert(1)</script>") is None
    assert sniff(b"%PDF-1.7 ...") is None


def test_rejects_files_that_are_not_images() -> None:
    with pytest.raises(AppError) as err:
        process_image(b"GIF89a" + b"\x00" * 100)
    assert err.value.code == "INVALID_FILE"
    with pytest.raises(AppError):
        process_image(b"\xff\xd8\xff" + b"not really a jpeg")


def test_rejects_decompression_bombs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)  # a small limit to trigger the guard
    with pytest.raises(AppError) as err:
        process_image(jpeg(200, 200))
    assert "too large" in err.value.message


def test_strips_metadata_and_resizes() -> None:
    exif = Image.Exif()
    exif[0x010F] = "Phone maker"  # Make
    exif[0x8825] = {1: "N", 2: (12.0, 58.0, 0.0)}  # GPS latitude
    processed = process_image(jpeg(4000, 3000, exif=exif.tobytes()))
    assert (processed.width, processed.height) == (2048, 1536)
    with Image.open(io.BytesIO(processed.full)) as out:
        assert not out.getexif()
    with Image.open(io.BytesIO(processed.thumbnail)) as thumb:
        assert max(thumb.size) == 480


def test_applies_exif_orientation() -> None:
    exif = Image.Exif()
    exif[0x0112] = 6  # rotated 90 degrees: a portrait photo stored landscape
    processed = process_image(jpeg(800, 600, exif=exif.tobytes()))
    assert (processed.width, processed.height) == (600, 800)


# --- Storage ----------------------------------------------------------------------------------


async def test_local_storage_round_trip_and_traversal_guard(tmp_path: object) -> None:
    storage = LocalStorage(str(tmp_path))
    await storage.put("a/b.jpg", b"123", "image/jpeg")
    assert await storage.get("a/b.jpg") == b"123"
    assert await storage.signed_url("a/b.jpg", expires_seconds=60, download_name=None) is None
    await storage.delete("a/b.jpg")
    assert await storage.get("a/b.jpg") is None
    with pytest.raises(ValueError):
        await storage.put("../escape.jpg", b"x", "image/jpeg")


async def test_s3_storage_with_signed_urls() -> None:
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="private")
        storage = S3Storage(
            "private",
            endpoint_url=None,
            region="us-east-1",
            access_key_id="x",
            secret_access_key="y",
            client=client,
        )
        await storage.put("photos/1.jpg", b"img", "image/jpeg")
        assert await storage.get("photos/1.jpg") == b"img"
        assert await storage.get("photos/missing.jpg") is None
        url = await storage.signed_url("photos/1.jpg", expires_seconds=300, download_name="me.jpg")
        assert url is not None and "Signature" in url and "attachment" in url
        await storage.delete("photos/1.jpg")
        assert await storage.get("photos/1.jpg") is None
