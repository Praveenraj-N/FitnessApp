"""Meal photo → detected foods → our nutrition data → user review → diary.

The model only names foods and estimates portions. Calories and macros are always looked up in
`food_items` for the grams on screen, and nothing reaches the diary until the user confirms.
"""

import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import structlog
from anyio import to_thread
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.common import ProviderError, Usage
from app.ai.food_classification.matcher import match_label
from app.ai.food_classification.portions import clamp_grams, default_grams
from app.ai.food_detection.base import DetectedFood, FoodRecognitionProvider, RecognitionHints
from app.ai.providers import get_vision_provider
from app.ai.usage import enforce, record
from app.core.config import get_settings
from app.core.errors import AppError, not_found
from app.database.session import SessionFactory
from app.integrations.storage.base import ObjectStorage
from app.integrations.storage.service import get_storage
from app.jobs.queue import JobQueue, job
from app.models.ai import FoodScan, FoodScanItem
from app.models.enums import AIFeature, LogSource, ScanStatus
from app.models.nutrition import FoodItem, FoodLog
from app.models.user import User
from app.repositories import foods, users
from app.schemas.ai import (
    FoodBrief,
    ScanConfirm,
    ScanItemCreate,
    ScanItemOut,
    ScanItemUpdate,
    ScanOut,
    ScanTotals,
)
from app.services import nutrition_service
from app.services.image_processing import process_image
from app.utils.ids import uuid7

logger = structlog.get_logger(__name__)

SCAN_IMAGE_MAX_SIDE = 1568  # the vision model's recommended long edge
LOW_CONFIDENCE = 0.5
MAX_ITEMS = 20
ERROR_MESSAGES = {
    "NOT_FOOD": "We couldn't find food in this photo. Try again with the plate filling the frame.",
    "PROVIDER_UNAVAILABLE": "Food scanning isn't available right now. Try again soon.",
    "AI_PARSE_ERROR": "The photo analysis came back unreadable. Try again.",
    "AI_REFUSED": "This photo couldn't be analysed. Try another photo.",
    "INTERNAL_ERROR": "Something went wrong while analysing this photo. Try again.",
    "TIMEOUT": "Analysing this photo took too long. Try again.",
}
EDITABLE = (ScanStatus.COMPLETED,)


# --- Output -----------------------------------------------------------------------------------


def _brief(food: FoodItem) -> FoodBrief:
    return FoodBrief(id=food.id, name=food.name, calories_per_100=float(food.calories_per_100))


def _f(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


async def scan_out(db: AsyncSession, scan: FoodScan) -> ScanOut:
    items = scan.items
    ids = {i.food_id for i in items if i.food_id} | {c for i in items for c in i.candidate_food_ids}
    food_map = await foods.get_many_visible(db, scan.user_id, list(ids))
    out_items = []
    totals = ScanTotals()
    for item in items:
        food = food_map.get(item.food_id) if item.food_id else None
        out_items.append(
            ScanItemOut(
                id=item.id,
                position=item.position,
                detected_label=item.detected_label,
                confidence=_f(item.confidence),
                low_confidence=item.confidence is not None
                and item.confidence < Decimal(str(LOW_CONFIDENCE)),
                household_measure=item.household_measure,
                notes=item.model_notes,
                estimated_grams=_f(item.estimated_grams),
                food=_brief(food) if food else None,
                suggestions=[_brief(food_map[c]) for c in item.candidate_food_ids if c in food_map],
                grams=_f(item.grams),
                calories=_f(item.calories),
                protein_g=_f(item.protein_g),
                carbs_g=_f(item.carbs_g),
                fat_g=_f(item.fat_g),
                user_added=item.user_added,
                user_edited=item.user_edited,
            )
        )
        if food is not None:
            totals.calories += float(item.calories or 0)
            totals.protein_g += float(item.protein_g or 0)
            totals.carbs_g += float(item.carbs_g or 0)
            totals.fat_g += float(item.fat_g or 0)
    for field in ScanTotals.model_fields:
        setattr(totals, field, round(getattr(totals, field), 1))
    has_image = scan.image_key is not None and scan.status not in (ScanStatus.DISCARDED,)
    return ScanOut(
        id=scan.id,
        status=scan.status,
        provider=scan.provider,
        is_demo=scan.provider == "mock",
        is_food_image=scan.is_food_image,
        error_code=scan.error_code,
        error_message=ERROR_MESSAGES.get(scan.error_code or "") if scan.error_code else None,
        items=out_items,
        totals=totals,
        unresolved_count=sum(1 for i in items if i.food_id is None),
        image_url=f"{get_settings().api_prefix}/nutrition/scans/{scan.id}/image"
        if has_image
        else None,
        created_at=scan.created_at,
        confirmed_at=scan.confirmed_at,
    )


def _apply_nutrition(item: FoodScanItem, food: FoodItem | None, grams: Decimal | None) -> None:
    """Nutrition always comes from the food database for the grams on screen."""
    item.food_id = food.id if food else None
    item.grams = grams
    if food is None or grams is None:
        item.calories = item.protein_g = item.carbs_g = item.fat_g = None
        return
    n = nutrition_service._nutrients(food, grams)
    item.calories, item.protein_g, item.carbs_g, item.fat_g = (
        n.calories,
        n.protein_g,
        n.carbs_g,
        n.fat_g,
    )


# --- Create and process -----------------------------------------------------------------------


async def create_scan(
    db: AsyncSession, storage: ObjectStorage, queue: JobQueue, user: User, data: bytes
) -> ScanOut:
    await enforce(db, user, AIFeature.FOOD_SCAN)
    processed = await to_thread.run_sync(process_image, data, SCAN_IMAGE_MAX_SIDE)
    scan_id = uuid7()
    key = f"food-scans/{user.id}/{scan_id}.jpg"
    await storage.put(key, processed.full, processed.content_type)
    scan = FoodScan(id=scan_id, user_id=user.id, image_key=key, status=ScanStatus.PENDING)
    db.add(scan)
    try:
        await db.commit()
    except Exception:
        await storage.delete(key)
        raise
    await db.refresh(scan, ["items"])
    await queue.enqueue("process_food_scan", scan_id=scan.id)
    return await scan_out(db, scan)


@job("process_food_scan")
async def process_food_scan_job(scan_id: UUID) -> None:
    async with SessionFactory() as db:
        await process_scan(db, get_storage(), get_vision_provider(), scan_id)


async def process_scan(
    db: AsyncSession, storage: ObjectStorage, provider: FoodRecognitionProvider, scan_id: UUID
) -> None:
    scan = await db.get(FoodScan, scan_id)
    if scan is None or scan.status is not ScanStatus.PENDING or scan.image_key is None:
        return
    scan.status = ScanStatus.PROCESSING
    scan.provider, scan.model = provider.name, provider.model
    await db.commit()

    started = time.monotonic()
    error_code: str | None = None
    try:
        image = await storage.get(scan.image_key)
        if image is None:
            raise ProviderError("INTERNAL_ERROR", "Scan image missing")
        profile = await users.get_profile(db, scan.user_id)
        hints = RecognitionHints(diet=profile.diet_preference.value if profile else None)
        result = await provider.recognize(image, hints=hints)
    except ProviderError as exc:
        error_code = exc.code
    except Exception:
        logger.exception("scan_failed", scan_id=str(scan_id))
        error_code = "INTERNAL_ERROR"

    latency = int((time.monotonic() - started) * 1000)
    scan.latency_ms = latency
    scan.completed_at = datetime.now(UTC)
    if error_code is not None:
        scan.status, scan.error_code = ScanStatus.FAILED, error_code
        record(
            db,
            user_id=scan.user_id,
            feature=AIFeature.FOOD_SCAN,
            provider=provider.name,
            model=provider.model,
            usage=Usage(),
            latency_ms=latency,
            error_code=error_code,
        )
        await db.commit()
        logger.info("scan_done", scan_id=str(scan_id), status="failed", error_code=error_code)
        return

    scan.provider, scan.model = result.provider, result.model
    scan.is_food_image = result.is_food_image
    scan.raw_response = result.raw
    record(
        db,
        user_id=scan.user_id,
        feature=AIFeature.FOOD_SCAN,
        provider=result.provider,
        model=result.model,
        usage=result.usage,
        latency_ms=latency,
    )
    if not result.is_food_image or not result.items:
        scan.status, scan.error_code = ScanStatus.FAILED, "NOT_FOOD"
        await db.commit()
        return

    try:
        await _store_items(db, scan, result.items)
    except Exception:
        logger.exception("scan_matching_failed", scan_id=str(scan_id))
        await db.rollback()
        scan = await db.get(FoodScan, scan_id)
        if scan is not None:
            scan.status, scan.error_code = ScanStatus.FAILED, "INTERNAL_ERROR"
            await db.commit()
        return
    scan.status = ScanStatus.COMPLETED
    await db.commit()
    logger.info(
        "scan_done",
        scan_id=str(scan_id),
        status="completed",
        items=len(result.items),
        latency_ms=latency,
    )


async def _store_items(
    db: AsyncSession, scan: FoodScan, detected_items: list[DetectedFood]
) -> None:
    for position, detected in enumerate(detected_items[:MAX_ITEMS]):
        match = await match_label(db, scan.user_id, detected.label)
        grams = (
            clamp_grams(detected.estimated_grams)
            if detected.estimated_grams
            else default_grams(match.food)
        )
        item = FoodScanItem(
            scan_id=scan.id,
            position=position,
            detected_label=detected.label,
            confidence=Decimal(str(round(detected.confidence, 2))),
            household_measure=detected.household_measure,
            model_notes=detected.notes,
            estimated_grams=grams,
            matched_food_id=match.food.id if match.food else None,
            match_score=Decimal(str(match.score)),
            candidate_food_ids=[c.id for c in match.candidates],
        )
        _apply_nutrition(item, match.food, grams)
        db.add(item)


async def resume_pending(queue: JobQueue) -> int:
    """Re-queues scans a restart interrupted (in-process jobs don't survive restarts)."""
    async with SessionFactory() as db:
        rows = (
            await db.execute(
                select(FoodScan).where(
                    FoodScan.status.in_([ScanStatus.PENDING, ScanStatus.PROCESSING])
                )
            )
        ).scalars()
        ids = []
        for scan in rows:
            scan.status = ScanStatus.PENDING
            ids.append(scan.id)
        await db.commit()
    for scan_id in ids:
        await queue.enqueue("process_food_scan", scan_id=scan_id)
    return len(ids)


# --- Review -----------------------------------------------------------------------------------


async def _owned(db: AsyncSession, user: User, scan_id: UUID) -> FoodScan:
    scan = await db.get(FoodScan, scan_id)
    if scan is None or scan.user_id != user.id or scan.status is ScanStatus.DISCARDED:
        raise not_found("Scan not found.")
    return scan


def _require_editable(scan: FoodScan) -> None:
    if scan.status not in EDITABLE:
        raise AppError("SCAN_NOT_EDITABLE", "This scan can't be changed any more.", 409)


async def get_scan(db: AsyncSession, user: User, scan_id: UUID) -> ScanOut:
    return await scan_out(db, await _owned(db, user, scan_id))


async def list_scans(db: AsyncSession, user: User, limit: int = 20) -> list[ScanOut]:
    rows = (
        await db.execute(
            select(FoodScan)
            .where(FoodScan.user_id == user.id, FoodScan.status != ScanStatus.DISCARDED)
            .order_by(FoodScan.created_at.desc())
            .limit(limit)
        )
    ).scalars()
    return [await scan_out(db, s) for s in rows]


async def _visible_food(db: AsyncSession, user: User, food_id: UUID) -> FoodItem:
    food = await foods.get_visible(db, user.id, food_id)
    if food is None:
        raise AppError(
            "VALIDATION_ERROR",
            "Choose a food from the list.",
            422,
            details=[{"field": "food_id", "issue": "unknown food"}],
        )
    return food


async def update_item(
    db: AsyncSession, user: User, scan_id: UUID, item_id: UUID, data: ScanItemUpdate
) -> ScanOut:
    scan = await _owned(db, user, scan_id)
    _require_editable(scan)
    item = next((i for i in scan.items if i.id == item_id), None)
    if item is None:
        raise not_found("Item not found.")
    food = await _visible_food(db, user, data.food_id) if data.food_id else None
    if food is None and item.food_id:
        food = await foods.get_visible(db, user.id, item.food_id)
    grams = data.grams if data.grams is not None else item.grams
    if grams is None:
        grams = default_grams(food)
    _apply_nutrition(item, food, grams.quantize(Decimal("0.1")))
    item.user_edited = True
    await db.commit()
    return await scan_out(db, scan)


async def add_item(db: AsyncSession, user: User, scan_id: UUID, data: ScanItemCreate) -> ScanOut:
    scan = await _owned(db, user, scan_id)
    _require_editable(scan)
    if len(scan.items) >= MAX_ITEMS:
        raise AppError("VALIDATION_ERROR", f"A scan can have up to {MAX_ITEMS} foods.", 422)
    food = await _visible_food(db, user, data.food_id)
    item = FoodScanItem(
        scan_id=scan.id,
        position=max((i.position for i in scan.items), default=-1) + 1,
        user_added=True,
    )
    _apply_nutrition(item, food, data.grams.quantize(Decimal("0.1")))
    scan.items.append(item)
    await db.commit()
    return await scan_out(db, scan)


async def remove_item(db: AsyncSession, user: User, scan_id: UUID, item_id: UUID) -> ScanOut:
    scan = await _owned(db, user, scan_id)
    _require_editable(scan)
    item = next((i for i in scan.items if i.id == item_id), None)
    if item is None:
        raise not_found("Item not found.")
    scan.items.remove(item)
    await db.commit()
    return await scan_out(db, scan)


async def confirm(db: AsyncSession, user: User, scan_id: UUID, data: ScanConfirm) -> ScanOut:
    scan = await _owned(db, user, scan_id)
    _require_editable(scan)
    if not scan.items:
        raise AppError("VALIDATION_ERROR", "Add at least one food before saving.", 422)
    if any(i.food_id is None for i in scan.items):
        raise AppError(
            "SCAN_UNRESOLVED",
            "Choose a food for every item, or remove the ones you don't want to save.",
            422,
        )
    nutrition_service._check_date(data.log_date, await nutrition_service._today(db, user))
    food_map = await foods.get_many_visible(
        db, user.id, [i.food_id for i in scan.items if i.food_id]
    )
    now = datetime.now(UTC)
    for item in scan.items:
        food = food_map.get(item.food_id)  # type: ignore[arg-type]
        if food is None or item.grams is None:
            raise AppError(
                "SCAN_UNRESOLVED", "One of the foods is no longer available. Choose another.", 422
            )
        log = FoodLog(
            user_id=user.id,
            log_date=data.log_date,
            meal_type=data.meal_type,
            source=LogSource.SCAN,
            logged_at=now,
        )
        nutrition_service._apply(log, food, None, item.grams)
        # Keep the household measure as the label when the portion wasn't changed.
        if not item.user_edited and item.household_measure and not item.user_added:
            log.serving_label = item.household_measure[:120]
        db.add(log)
        await db.flush()
        item.food_log_id = log.id
    scan.status = ScanStatus.CONFIRMED
    scan.confirmed_at = now
    await db.commit()
    await nutrition_service._food_achievements(db, user)
    return await scan_out(db, scan)


async def discard(db: AsyncSession, storage: ObjectStorage, user: User, scan_id: UUID) -> None:
    scan = await _owned(db, user, scan_id)
    if scan.status is ScanStatus.CONFIRMED:
        raise AppError("SCAN_NOT_EDITABLE", "This scan is already in your diary.", 409)
    key = scan.image_key
    scan.status = ScanStatus.DISCARDED
    scan.image_key = None
    await db.commit()
    if key:
        await storage.delete(key)


async def scan_image(db: AsyncSession, storage: ObjectStorage, user: User, scan_id: UUID) -> bytes:
    scan = await _owned(db, user, scan_id)
    data = await storage.get(scan.image_key) if scan.image_key else None
    if data is None:
        raise not_found("Image not found.")
    return data


async def purge_old(db: AsyncSession, storage: ObjectStorage, *, days: int) -> int:
    """Deletes images of scans older than `days` (unconfirmed scans are deleted outright)."""
    cutoff = datetime.now(UTC) - timedelta(days=days)
    rows = list((await db.execute(select(FoodScan).where(FoodScan.created_at < cutoff))).scalars())
    keys = [s.image_key for s in rows if s.image_key is not None]
    for scan in rows:
        if scan.status is ScanStatus.CONFIRMED:
            scan.image_key = None
        else:
            await db.delete(scan)
    await db.commit()
    for key in keys:
        await storage.delete(key)
    return len(rows)
