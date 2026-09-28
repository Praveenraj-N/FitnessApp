"""Admin management of reference data: foods, exercises, meal plans and announcements.

Nutrient values of foods from external datasets (USDA, INDB) can't be edited here: they keep
their provenance. Admin-created foods are fully editable. Every change is audit-logged.
"""

import csv
import io
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.models.content import Announcement
from app.models.enums import FoodSource
from app.models.meal_plans import MealPlan, UserMealPlan
from app.models.nutrition import FoodCategory, FoodItem, FoodServing
from app.models.user import User
from app.models.workouts import Exercise
from app.repositories import workouts as workout_repo
from app.schemas.admin import (
    AdminExerciseIn,
    AdminExerciseRow,
    AdminExerciseUpdate,
    AdminFoodCreate,
    AdminFoodDetail,
    AdminFoodRow,
    AdminFoodUpdate,
    AdminMealPlanRow,
    AdminMealPlanUpdate,
    AdminServing,
    AnnouncementIn,
    AnnouncementOut,
    ImportResult,
    ImportRowResult,
)
from app.schemas.common import Page
from app.services import audit_service
from app.services.audit_service import RequestContext
from app.services.nutrition_math import search_text_for

NUTRIENTS = (
    "calories_per_100",
    "protein_per_100",
    "carbs_per_100",
    "fat_per_100",
    "fiber_per_100",
    "sugar_per_100",
    "sodium_mg_per_100",
)
MAX_IMPORT_ROWS = 2000


def _f(v: Decimal | None) -> float | None:
    return float(v) if v is not None else None


def _audit(
    db: AsyncSession,
    ctx: RequestContext,
    actor: User,
    action: str,
    kind: str,
    target: Any,
    **meta: Any,
) -> None:
    audit_service.record(
        db,
        action,
        ctx,
        actor_user_id=actor.id,
        target_type=kind,
        target_id=str(target),
        metadata=meta,
    )


# --- Foods ------------------------------------------------------------------------------------


def _food_row(f: FoodItem) -> AdminFoodRow:
    return AdminFoodRow(
        id=f.id,
        name=f.name,
        aliases=f.aliases,
        category=f.category.name if f.category else None,
        diet_type=f.diet_type,
        calories_per_100=float(f.calories_per_100),
        protein_per_100=float(f.protein_per_100),
        carbs_per_100=float(f.carbs_per_100),
        fat_per_100=float(f.fat_per_100),
        source=f.source,
        verified=f.verified,
        is_active=f.is_active,
        servings=len(f.servings),
    )


def _food_detail(f: FoodItem) -> AdminFoodDetail:
    return AdminFoodDetail(
        **_food_row(f).model_dump(),
        category_slug=f.category.slug if f.category else None,
        cuisine=f.cuisine,
        fiber_per_100=_f(f.fiber_per_100),
        sugar_per_100=_f(f.sugar_per_100),
        sodium_mg_per_100=_f(f.sodium_mg_per_100),
        source_ref=f.source_ref,
        source_description=f.source_description,
        serving_list=[
            AdminServing(label=s.label, grams=s.grams, is_default=s.is_default) for s in f.servings
        ],
        nutrients_editable=f.source is FoodSource.ADMIN,
    )


async def list_foods(
    db: AsyncSession,
    *,
    q: str | None,
    source: FoodSource | None,
    verified: bool | None,
    active: bool | None,
    limit: int,
    offset: int,
) -> Page[AdminFoodRow]:
    # The shared food database only; people's private custom foods aren't admin data.
    stmt = select(FoodItem).where(FoodItem.created_by_user_id.is_(None))
    if q:
        stmt = stmt.where(FoodItem.search_text.ilike(f"%{q.strip().lower()}%"))
    if source:
        stmt = stmt.where(FoodItem.source == source)
    if verified is not None:
        stmt = stmt.where(FoodItem.verified.is_(verified))
    if active is not None:
        stmt = stmt.where(FoodItem.is_active.is_(active))
    total = int(await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (
        (await db.execute(stmt.order_by(FoodItem.name).limit(limit).offset(offset)))
        .unique()
        .scalars()
    )
    return Page(items=[_food_row(f) for f in rows], total=total)


async def _global_food(db: AsyncSession, food_id: UUID) -> FoodItem:
    food = (
        (
            await db.execute(
                select(FoodItem).where(
                    FoodItem.id == food_id, FoodItem.created_by_user_id.is_(None)
                )
            )
        )
        .unique()
        .scalar_one_or_none()
    )
    if food is None:
        raise not_found("Food not found.")
    return food


async def get_food(db: AsyncSession, food_id: UUID) -> AdminFoodDetail:
    return _food_detail(await _global_food(db, food_id))


async def _category_id(db: AsyncSession, slug: str | None) -> UUID | None:
    if not slug:
        return None
    category = (
        await db.execute(select(FoodCategory).where(FoodCategory.slug == slug))
    ).scalar_one_or_none()
    if category is None:
        raise AppError(
            "VALIDATION_ERROR",
            f"Unknown category '{slug}'.",
            422,
            details=[{"field": "category_slug", "issue": "unknown"}],
        )
    return category.id


def _set_servings(food: FoodItem, servings: list[AdminServing]) -> None:
    has_default = any(s.is_default for s in servings)
    food.servings.clear()
    for index, s in enumerate(servings):
        food.servings.append(
            FoodServing(
                label=s.label,
                grams=s.grams,
                is_default=s.is_default or (not has_default and index == 0),
                sort_order=index,
            )
        )


def _snapshot(food: FoodItem) -> dict[str, Any]:
    return {
        "name": food.name,
        "aliases": list(food.aliases),
        "diet_type": food.diet_type.value,
        "is_active": food.is_active,
        "verified": food.verified,
        **{k: str(getattr(food, k)) if getattr(food, k) is not None else None for k in NUTRIENTS},
        "servings": [f"{s.label}={s.grams}" for s in food.servings],
    }


async def create_food(
    db: AsyncSession,
    actor: User,
    data: AdminFoodCreate,
    ctx: RequestContext,
    *,
    source_ref: str | None = None,
) -> AdminFoodDetail:
    food = FoodItem(
        name=data.name,
        aliases=data.aliases,
        search_text=search_text_for(data.name, data.aliases),
        category_id=await _category_id(db, data.category_slug),
        cuisine=data.cuisine,
        diet_type=data.diet_type,
        source=FoodSource.ADMIN,
        source_ref=source_ref,
        source_description=data.source_description,
        verified=data.verified,
        is_active=True,
        **{k: getattr(data, k) for k in NUTRIENTS},
    )
    _set_servings(food, data.servings)
    db.add(food)
    await db.flush()
    _audit(db, ctx, actor, "admin.food_created", "food", food.id, after=_snapshot(food))
    await db.commit()
    return await get_food(db, food.id)


async def update_food(
    db: AsyncSession, actor: User, food_id: UUID, data: AdminFoodUpdate, ctx: RequestContext
) -> AdminFoodDetail:
    food = await _global_food(db, food_id)
    before = _snapshot(food)
    fields = data.model_fields_set
    touched_nutrients = [k for k in NUTRIENTS if k in fields]
    if touched_nutrients and food.source is not FoodSource.ADMIN:
        raise AppError(
            "NUTRIENTS_LOCKED",
            "Nutrients of dataset foods can't be edited. Create an admin food instead.",
            422,
        )
    if touched_nutrients:
        merged = {k: getattr(data, k) if k in fields else getattr(food, k) for k in NUTRIENTS}
        try:
            AdminFoodCreate(name=food.name, diet_type=food.diet_type, **merged)
        except ValidationError as exc:
            raise AppError(
                "VALIDATION_ERROR", str(exc.errors()[0]["msg"]).removeprefix("Value error, "), 422
            ) from exc
        for k in touched_nutrients:
            setattr(food, k, merged[k])
    if "name" in fields and data.name:
        food.name = data.name
    if "aliases" in fields and data.aliases is not None:
        food.aliases = AdminFoodCreate.model_validate(
            {
                "name": food.name,
                "diet_type": food.diet_type,
                "aliases": data.aliases,
                **{k: getattr(food, k) for k in NUTRIENTS},
            }
        ).aliases
    if "category_slug" in fields:
        food.category_id = await _category_id(db, data.category_slug)
    if "cuisine" in fields:
        food.cuisine = data.cuisine
    if "diet_type" in fields and data.diet_type:
        food.diet_type = data.diet_type
    if "is_active" in fields and data.is_active is not None:
        food.is_active = data.is_active
    if "servings" in fields and data.servings is not None:
        _set_servings(food, data.servings)
    food.search_text = search_text_for(food.name, food.aliases)
    after = _snapshot(food)
    if after != before:
        _audit(db, ctx, actor, "admin.food_updated", "food", food.id, before=before, after=after)
    await db.commit()
    return await get_food(db, food.id)


async def verify_food(
    db: AsyncSession, actor: User, food_id: UUID, verified: bool, ctx: RequestContext
) -> AdminFoodDetail:
    food = await _global_food(db, food_id)
    if food.verified != verified:
        _audit(
            db,
            ctx,
            actor,
            "admin.food_verified",
            "food",
            food.id,
            before=food.verified,
            after=verified,
        )
        food.verified = verified
        await db.commit()
    return await get_food(db, food.id)


# --- CSV import -------------------------------------------------------------------------------

IMPORT_COLUMNS = [
    "ref",
    "name",
    "aliases",
    "category",
    "diet_type",
    "calories",
    "protein_g",
    "carbs_g",
    "fat_g",
    "fiber_g",
    "sugar_g",
    "sodium_mg",
    "serving_label",
    "serving_grams",
    "source",
]
_REF = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")


def _dec(value: str | None) -> Decimal | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"'{value}' isn't a number") from exc


def _parse_row(raw: dict[str, str]) -> tuple[str, AdminFoodCreate]:
    ref = (raw.get("ref") or "").strip()
    if not _REF.match(ref):
        raise ValueError("ref is required: letters, numbers, '-', '_', '.' or ':' (up to 80)")
    servings = []
    if (raw.get("serving_label") or "").strip():
        servings.append(
            {
                "label": raw["serving_label"].strip(),
                "grams": _dec(raw.get("serving_grams")),
                "is_default": True,
            }
        )
    data = AdminFoodCreate.model_validate(
        {
            "name": (raw.get("name") or "").strip(),
            "aliases": [a for a in (raw.get("aliases") or "").split("|") if a.strip()],
            "category_slug": (raw.get("category") or "").strip() or None,
            "diet_type": (raw.get("diet_type") or "").strip(),
            "calories_per_100": _dec(raw.get("calories")),
            "protein_per_100": _dec(raw.get("protein_g")),
            "carbs_per_100": _dec(raw.get("carbs_g")),
            "fat_per_100": _dec(raw.get("fat_g")),
            "fiber_per_100": _dec(raw.get("fiber_g")),
            "sugar_per_100": _dec(raw.get("sugar_g")),
            "sodium_mg_per_100": _dec(raw.get("sodium_mg")),
            "servings": servings,
            "source_description": (raw.get("source") or "").strip() or None,
        }
    )
    return ref, data


def _messages(exc: Exception) -> list[str]:
    if isinstance(exc, ValidationError):
        out = []
        for e in exc.errors():
            field = ".".join(str(p) for p in e["loc"]) or "row"
            out.append(f"{field}: {str(e['msg']).removeprefix('Value error, ')}")
        return out
    return [str(exc)]


def _validate_rows(
    rows: list[dict[str, str]], categories: set[str], existing_refs: set[str]
) -> tuple[list[ImportRowResult], list[tuple[str, AdminFoodCreate]]]:
    results: list[ImportRowResult] = []
    seen: set[str] = set()
    parsed: list[tuple[str, AdminFoodCreate]] = []
    for number, raw in enumerate(rows, start=2):  # row 1 is the header
        try:
            ref, data = _parse_row(raw)
            problems = []
            if ref in seen:
                problems.append(f"ref '{ref}' appears more than once")
            if data.category_slug and data.category_slug not in categories:
                problems.append(f"category: unknown '{data.category_slug}'")
            if problems:
                raise ValueError("; ".join(problems))
            seen.add(ref)
            parsed.append((ref, data))
            results.append(
                ImportRowResult(
                    row=number,
                    name=data.name,
                    action="update" if ref in existing_refs else "create",
                )
            )
        except (ValueError, ValidationError) as exc:
            results.append(
                ImportRowResult(
                    row=number,
                    name=(raw.get("name") or None),
                    action="error",
                    errors=_messages(exc),
                )
            )

    return results, parsed


async def import_foods(
    db: AsyncSession, actor: User, content: bytes, *, dry_run: bool, ctx: RequestContext
) -> ImportResult:
    """Creates or updates admin foods keyed by `ref`. A dry run validates without saving."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError("INVALID_FILE", "Save the file as UTF-8 CSV and try again.", 400) from exc
    reader = csv.DictReader(io.StringIO(text))
    missing = [
        c
        for c in ("ref", "name", "diet_type", "calories", "protein_g", "carbs_g", "fat_g")
        if c not in (reader.fieldnames or [])
    ]
    if missing:
        raise AppError("INVALID_FILE", f"Missing columns: {', '.join(missing)}.", 400)
    rows = list(reader)
    if len(rows) > MAX_IMPORT_ROWS:
        raise AppError("INVALID_FILE", f"Import up to {MAX_IMPORT_ROWS} rows at a time.", 400)

    existing = {
        f.source_ref: f
        for f in (
            await db.execute(
                select(FoodItem).where(
                    FoodItem.source == FoodSource.ADMIN, FoodItem.created_by_user_id.is_(None)
                )
            )
        )
        .unique()
        .scalars()
        if f.source_ref
    }
    categories = {c.slug for c in (await db.execute(select(FoodCategory))).scalars()}
    results, parsed = _validate_rows(rows, categories, set(existing))

    errors = sum(1 for r in results if r.action == "error")
    created = sum(1 for r in results if r.action == "create")
    updated = sum(1 for r in results if r.action == "update")
    if dry_run or errors:
        # Nothing is saved if any row has a problem: fix the file and import it again.
        return ImportResult(
            dry_run=True, created=created, updated=updated, errors=errors, rows=results
        )

    category_ids = {c.slug: c.id for c in (await db.execute(select(FoodCategory))).scalars()}
    for ref, data in parsed:
        food = existing.get(ref)
        if food is None:
            food = FoodItem(
                source=FoodSource.ADMIN, source_ref=ref, created_by_user_id=None, is_active=True
            )
            db.add(food)
        food.name = data.name
        food.aliases = data.aliases
        food.search_text = search_text_for(data.name, data.aliases)
        food.category_id = category_ids.get(data.category_slug) if data.category_slug else None
        food.diet_type = data.diet_type
        food.source_description = data.source_description
        for k in NUTRIENTS:
            setattr(food, k, getattr(data, k))
        if data.servings:
            _set_servings(food, data.servings)
    _audit(
        db, ctx, actor, "admin.foods_imported", "food", "import", created=created, updated=updated
    )
    await db.commit()
    return ImportResult(dry_run=False, created=created, updated=updated, errors=0, rows=results)


# --- Exercises --------------------------------------------------------------------------------


def _exercise_row(e: Exercise) -> AdminExerciseRow:
    return AdminExerciseRow(
        id=e.id,
        slug=e.slug,
        name=e.name,
        primary_muscle=e.primary_muscle.name,
        equipment=e.equipment,
        difficulty=e.difficulty,
        is_active=e.is_active,
        is_custom=e.created_by_user_id is not None,
    )


async def list_exercises(
    db: AsyncSession, *, q: str | None, active: bool | None, limit: int, offset: int
) -> Page[AdminExerciseRow]:
    stmt = select(Exercise).where(Exercise.created_by_user_id.is_(None))
    if q:
        stmt = stmt.where(Exercise.search_text.ilike(f"%{q.strip().lower()}%"))
    if active is not None:
        stmt = stmt.where(Exercise.is_active.is_(active))
    total = int(await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (
        (await db.execute(stmt.order_by(Exercise.name).limit(limit).offset(offset)))
        .unique()
        .scalars()
    )
    return Page(items=[_exercise_row(e) for e in rows], total=total)


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80]


async def create_exercise(
    db: AsyncSession, actor: User, data: AdminExerciseIn, ctx: RequestContext
) -> AdminExerciseRow:
    muscle = await workout_repo.muscle_group_by_slug(db, data.primary_muscle_slug)
    if muscle is None:
        raise AppError(
            "VALIDATION_ERROR",
            "Unknown muscle group.",
            422,
            details=[{"field": "primary_muscle_slug", "issue": "unknown"}],
        )
    slug = _slugify(data.name)
    taken = await db.scalar(select(func.count()).select_from(Exercise).where(Exercise.slug == slug))
    if taken:
        raise AppError("CONFLICT", "An exercise with that name already exists.", 409)
    aliases = [a.strip().lower() for a in data.aliases if a.strip()]
    exercise = Exercise(
        slug=slug,
        name=data.name,
        aliases=aliases,
        search_text=search_text_for(data.name, aliases),
        description=data.description,
        primary_muscle_group_id=muscle.id,
        equipment=data.equipment,
        difficulty=data.difficulty,
        mechanic=data.mechanic,
        tracking_type=data.tracking_type,
        instructions=[i.strip() for i in data.instructions if i.strip()],
        safety_notes=data.safety_notes,
        video_url=data.video_url,
        is_active=True,
    )
    db.add(exercise)
    await db.flush()
    _audit(db, ctx, actor, "admin.exercise_created", "exercise", exercise.id, slug=slug)
    await db.commit()
    await db.refresh(exercise)
    return _exercise_row(exercise)


async def update_exercise(
    db: AsyncSession, actor: User, exercise_id: UUID, data: AdminExerciseUpdate, ctx: RequestContext
) -> AdminExerciseRow:
    exercise = (
        (
            await db.execute(
                select(Exercise).where(
                    Exercise.id == exercise_id, Exercise.created_by_user_id.is_(None)
                )
            )
        )
        .unique()
        .scalar_one_or_none()
    )
    if exercise is None:
        raise not_found("Exercise not found.")
    changes = data.model_dump(exclude_unset=True)
    before = {k: getattr(exercise, k) for k in changes}
    if changes.get("aliases") is not None:
        changes["aliases"] = [a.strip().lower() for a in changes["aliases"] if a.strip()]
    if changes.get("difficulty", "") is None:
        del changes["difficulty"]
    for key, value in changes.items():
        setattr(exercise, key, value)
    exercise.search_text = search_text_for(exercise.name, exercise.aliases)
    _audit(
        db,
        ctx,
        actor,
        "admin.exercise_updated",
        "exercise",
        exercise.id,
        before={k: str(v) for k, v in before.items()},
        after={k: str(v) for k, v in changes.items()},
    )
    await db.commit()
    await db.refresh(exercise)
    return _exercise_row(exercise)


# --- Meal plans -------------------------------------------------------------------------------


async def list_meal_plans(db: AsyncSession) -> list[AdminMealPlanRow]:
    followers = func.count(UserMealPlan.id).filter(UserMealPlan.is_active.is_(True))
    rows = (
        await db.execute(
            select(MealPlan, followers)
            .outerjoin(UserMealPlan, UserMealPlan.meal_plan_id == MealPlan.id)
            .group_by(MealPlan.id)
            .order_by(MealPlan.sort_order)
        )
    ).all()
    return [
        AdminMealPlanRow(
            slug=p.slug,
            name=p.name,
            diet_type=p.diet_type,
            target_calories=p.target_calories,
            is_premium=p.is_premium,
            is_published=p.is_published,
            followers=count,
        )
        for p, count in rows
    ]


async def update_meal_plan(
    db: AsyncSession, actor: User, slug: str, data: AdminMealPlanUpdate, ctx: RequestContext
) -> AdminMealPlanRow:
    plan = (await db.execute(select(MealPlan).where(MealPlan.slug == slug))).scalar_one_or_none()
    if plan is None:
        raise not_found("Meal plan not found.")
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    before = {k: getattr(plan, k) for k in changes}
    for key, value in changes.items():
        setattr(plan, key, value)
    _audit(
        db,
        ctx,
        actor,
        "admin.meal_plan_updated",
        "meal_plan",
        plan.slug,
        before=before,
        after=changes,
    )
    await db.commit()
    return next(p for p in await list_meal_plans(db) if p.slug == slug)


# --- Announcements ----------------------------------------------------------------------------


def _announcement(a: Announcement) -> AnnouncementOut:
    return AnnouncementOut(
        id=a.id,
        title=a.title,
        body=a.body,
        link_href=a.link_href,
        link_label=a.link_label,
        starts_on=a.starts_on,
        ends_on=a.ends_on,
        is_published=a.is_published,
        created_at=a.created_at,
        updated_at=a.updated_at,
    )


async def list_announcements(db: AsyncSession) -> list[AnnouncementOut]:
    rows = await db.execute(select(Announcement).order_by(Announcement.created_at.desc()))
    return [_announcement(a) for a in rows.scalars()]


async def active_announcements(db: AsyncSession, today: date) -> list[AnnouncementOut]:
    rows = await db.execute(
        select(Announcement)
        .where(
            Announcement.is_published.is_(True),
            or_(Announcement.starts_on.is_(None), Announcement.starts_on <= today),
            or_(Announcement.ends_on.is_(None), Announcement.ends_on >= today),
        )
        .order_by(Announcement.created_at.desc())
        .limit(3)
    )
    return [_announcement(a) for a in rows.scalars()]


async def save_announcement(
    db: AsyncSession,
    actor: User,
    data: AnnouncementIn,
    ctx: RequestContext,
    announcement_id: UUID | None = None,
) -> AnnouncementOut:
    if announcement_id is None:
        item = Announcement(created_by_user_id=actor.id)
        db.add(item)
        action = "admin.announcement_created"
    else:
        found = await db.get(Announcement, announcement_id)
        if found is None:
            raise not_found("Announcement not found.")
        item = found
        action = "admin.announcement_updated"
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    await db.flush()
    _audit(db, ctx, actor, action, "announcement", item.id, after=data.model_dump(mode="json"))
    await db.commit()
    await db.refresh(item)
    return _announcement(item)


async def delete_announcement(
    db: AsyncSession, actor: User, announcement_id: UUID, ctx: RequestContext
) -> None:
    item = await db.get(Announcement, announcement_id)
    if item is None:
        raise not_found("Announcement not found.")
    _audit(db, ctx, actor, "admin.announcement_deleted", "announcement", item.id, title=item.title)
    await db.delete(item)
    await db.commit()
