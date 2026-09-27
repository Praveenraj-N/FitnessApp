"""Body measurements, the weight trend and private progress photos."""

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import structlog
from anyio import to_thread
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, not_found
from app.integrations.storage.base import ObjectStorage
from app.models.enums import PhotoPose
from app.models.progress import BodyMeasurement, ProgressPhoto
from app.models.user import User
from app.repositories import goals, users
from app.schemas.progress import (
    MEASUREMENT_FIELDS,
    MeasurementChange,
    MeasurementIn,
    MeasurementOut,
    PhotoOut,
    ProgressSummary,
    WeightPoint,
    WeightSeries,
)
from app.services import progress_math
from app.services.image_processing import process_image
from app.services.user_service import user_today
from app.utils.ids import uuid7

logger = structlog.get_logger(__name__)
MAX_PAST_DAYS = 3650


def _f(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def measurement_out(m: BodyMeasurement) -> MeasurementOut:
    return MeasurementOut(
        measured_on=m.measured_on,
        weight_kg=_f(m.weight_kg),
        body_fat_pct=_f(m.body_fat_pct),
        waist_cm=_f(m.waist_cm),
        chest_cm=_f(m.chest_cm),
        hip_cm=_f(m.hip_cm),
        arm_cm=_f(m.arm_cm),
        thigh_cm=_f(m.thigh_cm),
        neck_cm=_f(m.neck_cm),
        notes=m.notes,
    )


async def _today(db: AsyncSession, user: User) -> date:
    return user_today(await users.get_profile(db, user.id))


def _check_date(day: date, today: date) -> None:
    if day > today or day < today - timedelta(days=MAX_PAST_DAYS):
        raise AppError(
            "INVALID_DATE",
            "Choose today or a past date.",
            422,
            details=[{"field": "date", "issue": "out of range"}],
        )


async def _measurements(
    db: AsyncSession, user_id: UUID, start: date | None = None, end: date | None = None
) -> list[BodyMeasurement]:
    stmt = select(BodyMeasurement).where(BodyMeasurement.user_id == user_id)
    if start is not None:
        stmt = stmt.where(BodyMeasurement.measured_on >= start)
    if end is not None:
        stmt = stmt.where(BodyMeasurement.measured_on <= end)
    result = await db.execute(stmt.order_by(BodyMeasurement.measured_on))
    return list(result.scalars())


async def list_measurements(
    db: AsyncSession, user: User, start: date | None, end: date | None
) -> list[MeasurementOut]:
    return [measurement_out(m) for m in await _measurements(db, user.id, start, end)]


async def upsert_measurement(
    db: AsyncSession, user: User, day: date, data: MeasurementIn
) -> MeasurementOut:
    _check_date(day, await _today(db, user))
    row = (
        await db.execute(
            select(BodyMeasurement).where(
                BodyMeasurement.user_id == user.id, BodyMeasurement.measured_on == day
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = BodyMeasurement(user_id=user.id, measured_on=day)
        db.add(row)
    for field in data.model_fields_set:
        setattr(row, field, getattr(data, field))
    if all(getattr(row, f) is None for f in MEASUREMENT_FIELDS):
        raise AppError("VALIDATION_ERROR", "Enter at least one measurement.", 422)

    # The newest weigh-in becomes the profile weight, keeping BMR and target estimates current.
    if "weight_kg" in data.model_fields_set and data.weight_kg is not None:
        newer = await db.scalar(
            select(func.count())
            .select_from(BodyMeasurement)
            .where(
                BodyMeasurement.user_id == user.id,
                BodyMeasurement.measured_on > day,
                BodyMeasurement.weight_kg.is_not(None),
            )
        )
        profile = await users.get_profile(db, user.id)
        if profile is not None and not newer:
            profile.weight_kg = data.weight_kg
    await db.commit()
    await db.refresh(row)
    return measurement_out(row)


async def delete_measurement(db: AsyncSession, user: User, day: date) -> None:
    row = (
        await db.execute(
            select(BodyMeasurement).where(
                BodyMeasurement.user_id == user.id, BodyMeasurement.measured_on == day
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise not_found("No entry for that date.")
    await db.delete(row)
    await db.commit()


async def weight_series(db: AsyncSession, user: User, days: int) -> WeightSeries:
    today = await _today(db, user)
    start = today - timedelta(days=days - 1)
    # Look back an extra week so the first points in range have a full trend window.
    rows = await _measurements(
        db, user.id, start - timedelta(days=progress_math.TREND_WINDOW_DAYS), today
    )
    weighed = [(m.measured_on, float(m.weight_kg)) for m in rows if m.weight_kg is not None]
    trended = [p for p in progress_math.moving_average(weighed) if p[0] >= start]
    goal = await goals.current(db, user.id, today)
    return WeightSeries(
        points=[WeightPoint(date=d, weight_kg=w, trend_kg=t) for d, w, t in trended],
        latest_kg=trended[-1][1] if trended else None,
        latest_on=trended[-1][0] if trended else None,
        trend_kg=trended[-1][2] if trended else None,
        change_kg=round(trended[-1][2] - trended[0][2], 2) if len(trended) > 1 else None,
        weekly_rate_kg=progress_math.weekly_rate([(d, t) for d, _, t in trended], today),
        goal_type=goal.goal_type if goal else None,
        target_weight_kg=_f(goal.target_weight_kg) if goal else None,
    )


async def summary(db: AsyncSession, user: User) -> ProgressSummary:
    rows = await _measurements(db, user.id)
    changes = []
    for field in MEASUREMENT_FIELDS:
        if field == "weight_kg":
            continue
        entries = [
            (m.measured_on, getattr(m, field)) for m in rows if getattr(m, field) is not None
        ]
        if not entries:
            continue
        latest_on, latest = entries[-1]
        earlier = [v for d, v in entries if d <= latest_on - timedelta(days=30)]
        changes.append(
            MeasurementChange(
                field=field,
                latest=float(latest),
                latest_on=latest_on,
                change_30d=round(float(latest - earlier[-1]), 1) if earlier else None,
            )
        )
    photos = await db.scalar(
        select(func.count()).select_from(ProgressPhoto).where(ProgressPhoto.user_id == user.id)
    )
    return ProgressSummary(
        weight=await weight_series(db, user, 90),
        measurements=changes,
        photos_count=photos or 0,
        entries_count=len(rows),
    )


# --- Photos -----------------------------------------------------------------------------------


def _photo_out(photo: ProgressPhoto) -> PhotoOut:
    base = f"{get_settings().api_prefix}/progress/photos/{photo.id}/image"
    return PhotoOut(
        id=photo.id,
        taken_on=photo.taken_on,
        pose=photo.pose,
        width=photo.width,
        height=photo.height,
        size_bytes=photo.size_bytes,
        created_at=photo.created_at,
        image_url=base,
        thumbnail_url=f"{base}?size=thumb",
        download_url=f"{base}?download=true",
    )


async def upload_photo(
    db: AsyncSession,
    storage: ObjectStorage,
    user: User,
    *,
    data: bytes,
    pose: PhotoPose,
    taken_on: date,
) -> PhotoOut:
    _check_date(taken_on, await _today(db, user))
    processed = await to_thread.run_sync(process_image, data)
    photo_id = uuid7()
    key = f"progress-photos/{user.id}/{photo_id}.jpg"
    thumb_key = f"progress-photos/{user.id}/{photo_id}-thumb.jpg"
    await storage.put(key, processed.full, processed.content_type)
    await storage.put(thumb_key, processed.thumbnail, processed.content_type)
    photo = ProgressPhoto(
        id=photo_id,
        user_id=user.id,
        taken_on=taken_on,
        pose=pose,
        storage_key=key,
        thumbnail_key=thumb_key,
        content_type=processed.content_type,
        size_bytes=len(processed.full),
        width=processed.width,
        height=processed.height,
    )
    db.add(photo)
    try:
        await db.commit()
    except Exception:
        # Don't leave orphaned files if the row couldn't be saved.
        await storage.delete(key)
        await storage.delete(thumb_key)
        raise
    await db.refresh(photo)
    return _photo_out(photo)


async def list_photos(db: AsyncSession, user: User) -> list[PhotoOut]:
    result = await db.execute(
        select(ProgressPhoto)
        .where(ProgressPhoto.user_id == user.id)
        .order_by(ProgressPhoto.taken_on.desc(), ProgressPhoto.pose)
    )
    return [_photo_out(p) for p in result.scalars()]


async def _owned_photo(db: AsyncSession, user: User, photo_id: UUID) -> ProgressPhoto:
    photo = await db.get(ProgressPhoto, photo_id)
    if photo is None or photo.user_id != user.id:
        raise not_found("Photo not found.")
    return photo


async def photo_image(
    db: AsyncSession,
    storage: ObjectStorage,
    user: User,
    photo_id: UUID,
    *,
    thumb: bool,
    download: bool,
) -> tuple[bytes | None, str | None, str]:
    """(bytes, None, filename) for local storage, or (None, signed_url, filename) for S3."""
    photo = await _owned_photo(db, user, photo_id)
    key = photo.thumbnail_key if thumb else photo.storage_key
    filename = f"fittrack-{photo.taken_on.isoformat()}-{photo.pose.value}.jpg"
    url = await storage.signed_url(
        key, expires_seconds=300, download_name=filename if download else None
    )
    if url is not None:
        return None, url, filename
    data = await storage.get(key)
    if data is None:
        logger.error("photo_object_missing", photo_id=str(photo.id))
        raise not_found("Photo not found.")
    return data, None, filename


async def delete_photo(
    db: AsyncSession, storage: ObjectStorage, user: User, photo_id: UUID
) -> None:
    photo = await _owned_photo(db, user, photo_id)
    keys = (photo.storage_key, photo.thumbnail_key)
    await db.delete(photo)
    await db.commit()
    for key in keys:
        await storage.delete(key)
