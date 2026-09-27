"""Idempotent loader for the committed food seed data (seeds/categories.csv, seeds/data/*.csv)."""

import csv
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import API_DIR
from app.models.enums import DietType, FoodSource
from app.models.nutrition import FoodCategory, FoodItem, FoodServing, SavedMealItem
from app.services.nutrition_math import search_text_for

SEEDS_DIR = API_DIR / "seeds"


@dataclass
class SeedResult:
    categories: int
    foods_created: int
    foods_updated: int
    servings_created: int
    servings_removed: int


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _decimal(value: str) -> Decimal | None:
    return Decimal(value) if value not in ("", None) else None


async def seed_foods(db: AsyncSession, seeds_dir: Path = SEEDS_DIR) -> SeedResult:
    categories: dict[str, FoodCategory] = {
        c.slug: c for c in (await db.execute(select(FoodCategory))).scalars()
    }
    for row in _read(seeds_dir / "categories.csv"):
        category = categories.get(row["slug"])
        if category is None:
            category = FoodCategory(slug=row["slug"])
            db.add(category)
            categories[row["slug"]] = category
        category.name = row["name"]
        category.sort_order = int(row["sort_order"])
    await db.flush()

    servings_by_ref: dict[str, list[dict[str, str]]] = {}
    for row in _read(seeds_dir / "data" / "servings.csv"):
        servings_by_ref.setdefault(row["source_ref"], []).append(row)

    existing = {
        (f.source, f.source_ref): f
        for f in (
            await db.execute(select(FoodItem).where(FoodItem.created_by_user_id.is_(None)))
        ).scalars()
    }
    created = updated = servings_created = servings_removed = 0
    referenced = set(
        (
            await db.execute(
                select(SavedMealItem.serving_id).where(SavedMealItem.serving_id.is_not(None))
            )
        )
        .scalars()
        .all()
    )
    for row in _read(seeds_dir / "data" / "foods.csv"):
        source = FoodSource(row["source"])
        food = existing.get((source, row["source_ref"]))
        if food is None:
            food = FoodItem(source=source, source_ref=row["source_ref"], servings=[])
            db.add(food)
            created += 1
        else:
            updated += 1
        _update_food(food, row, categories)
        added, removed = _sync_servings(
            food, servings_by_ref.get(row["source_ref"], []), referenced
        )
        servings_created += added
        servings_removed += removed

    await db.commit()
    return SeedResult(len(categories), created, updated, servings_created, servings_removed)


def _update_food(food: FoodItem, row: dict[str, str], categories: dict[str, FoodCategory]) -> None:
    aliases = [a for a in row["aliases"].split("|") if a]
    food.name = row["name"]
    food.aliases = aliases
    food.search_text = search_text_for(row["name"], aliases)
    food.category_id = categories[row["category"]].id
    food.cuisine = row["cuisine"] or None
    food.diet_type = DietType(row["diet_type"])
    food.calories_per_100 = Decimal(row["calories"])
    food.protein_per_100 = Decimal(row["protein_g"])
    food.carbs_per_100 = Decimal(row["carbs_g"])
    food.fat_per_100 = Decimal(row["fat_g"])
    food.fiber_per_100 = _decimal(row["fiber_g"])
    food.sugar_per_100 = _decimal(row["sugar_g"])
    food.sodium_mg_per_100 = _decimal(row["sodium_mg"])
    food.source_description = f"{row['usda_description']} ({row['usda_dataset']})"
    food.verified = True


def _sync_servings(
    food: FoodItem, rows: list[dict[str, str]], referenced: set[UUID | None]
) -> tuple[int, int]:
    """Matches portions by label so existing diary/saved-meal references stay valid."""
    created = removed = 0
    by_label = {s.label: s for s in food.servings}
    for serving_row in rows:
        serving = by_label.pop(serving_row["label"], None)
        if serving is None:
            serving = FoodServing(label=serving_row["label"])
            food.servings.append(serving)
            created += 1
        serving.grams = Decimal(serving_row["grams"])
        serving.sort_order = int(serving_row["sort_order"])
        serving.is_default = serving_row["is_default"] == "1"
    # Portions dropped from the seed data go, unless a saved meal still points at them.
    for stale in by_label.values():
        if stale.id in referenced:
            stale.is_default = False
            stale.sort_order = 999
        else:
            food.servings.remove(stale)
            removed += 1
    return created, removed
