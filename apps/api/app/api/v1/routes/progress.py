from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import RedirectResponse, Response

from app.api.deps import AppSettings, CurrentUser, DbSession, Limiter
from app.core.errors import AppError
from app.integrations.storage.base import ObjectStorage
from app.integrations.storage.service import get_storage
from app.models.enums import PhotoPose
from app.schemas.common import Envelope, Message, ok
from app.schemas.progress import (
    MeasurementIn,
    MeasurementOut,
    PhotoOut,
    ProgressSummary,
    WeightSeries,
)
from app.services import progress_service as svc

router = APIRouter(prefix="/progress", tags=["progress"])
Storage = Annotated[ObjectStorage, Depends(get_storage)]
_CHUNK = 256 * 1024


@router.get("/measurements", response_model=Envelope[list[MeasurementOut]])
async def list_measurements(
    user: CurrentUser,
    db: DbSession,
    start: date | None = None,
    end: date | None = None,
) -> Envelope[list[MeasurementOut]]:
    return ok(await svc.list_measurements(db, user, start, end))


@router.put("/measurements/{day}", response_model=Envelope[MeasurementOut])
async def upsert_measurement(
    day: date, data: MeasurementIn, user: CurrentUser, db: DbSession
) -> Envelope[MeasurementOut]:
    """Weight and body measurements for a date; logging again on the same date updates it."""
    return ok(await svc.upsert_measurement(db, user, day, data))


@router.delete("/measurements/{day}", response_model=Envelope[Message])
async def delete_measurement(day: date, user: CurrentUser, db: DbSession) -> Envelope[Message]:
    await svc.delete_measurement(db, user, day)
    return ok(Message(message="Entry deleted."))


@router.get("/weight", response_model=Envelope[WeightSeries])
async def weight(
    user: CurrentUser, db: DbSession, days: Annotated[int, Query(ge=7, le=730)] = 90
) -> Envelope[WeightSeries]:
    """Weigh-ins with a 7-day moving average, change and weekly rate."""
    return ok(await svc.weight_series(db, user, days))


@router.get("/summary", response_model=Envelope[ProgressSummary])
async def summary(user: CurrentUser, db: DbSession) -> Envelope[ProgressSummary]:
    return ok(await svc.summary(db, user))


@router.get("/photos", response_model=Envelope[list[PhotoOut]])
async def list_photos(user: CurrentUser, db: DbSession) -> Envelope[list[PhotoOut]]:
    return ok(await svc.list_photos(db, user))


@router.post("/photos", status_code=status.HTTP_201_CREATED, response_model=Envelope[PhotoOut])
async def upload_photo(
    user: CurrentUser,
    db: DbSession,
    storage: Storage,
    settings: AppSettings,
    limiter: Limiter,
    file: Annotated[UploadFile, File(description="JPEG, PNG, WebP or HEIC, up to 10 MB")],
    pose: Annotated[PhotoPose, Form()],
    taken_on: Annotated[date, Form()],
) -> Envelope[PhotoOut]:
    """Private progress photo. Re-encoded to strip location and other metadata."""
    await limiter.check("30/hour", "photos:user", str(user.id))
    # Read in chunks and stop at the limit instead of trusting Content-Length.
    chunks: list[bytes] = []
    size = 0
    while chunk := await file.read(_CHUNK):
        size += len(chunk)
        if size > settings.upload_max_bytes:
            raise AppError("FILE_TOO_LARGE", "Photos must be 10 MB or smaller.", 413)
        chunks.append(chunk)
    if size == 0:
        raise AppError("INVALID_FILE", "The file is empty.", 400)
    return ok(
        await svc.upload_photo(
            db, storage, user, data=b"".join(chunks), pose=pose, taken_on=taken_on
        )
    )


@router.get("/photos/{photo_id}/image", response_class=Response)
async def photo_image(
    photo_id: UUID,
    user: CurrentUser,
    db: DbSession,
    storage: Storage,
    size: Annotated[str, Query(pattern="^(full|thumb)$")] = "full",
    download: bool = False,
) -> Response:
    """Streams the image to its owner, or redirects to a short-lived signed URL (S3)."""
    data, url, filename = await svc.photo_image(
        db, storage, user, photo_id, thumb=size == "thumb", download=download
    )
    if url is not None:
        return RedirectResponse(url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    headers = {"Cache-Control": "private, max-age=300"}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return Response(content=data, media_type="image/jpeg", headers=headers)


@router.delete("/photos/{photo_id}", response_model=Envelope[Message])
async def delete_photo(
    photo_id: UUID, user: CurrentUser, db: DbSession, storage: Storage
) -> Envelope[Message]:
    await svc.delete_photo(db, storage, user, photo_id)
    return ok(Message(message="Photo deleted."))
