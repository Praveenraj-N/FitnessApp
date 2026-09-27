from sqlalchemy import func, select

from app.database.session import SessionFactory
from app.models.nutrition import FoodItem, FoodServing
from app.services.food_seed import seed_foods


async def test_seed_data_is_loaded_with_sources_and_defaults() -> None:
    async with SessionFactory() as db:
        count = await db.scalar(
            select(func.count()).select_from(FoodItem).where(FoodItem.created_by_user_id.is_(None))
        )
        assert count is not None and count >= 90
        idli = (
            (await db.execute(select(FoodItem).where(FoodItem.name == "Idli")))
            .unique()
            .scalar_one()
        )
        assert idli.source_ref == "2708346"
        assert "FNDDS" in (idli.source_description or "")
        assert idli.verified
        # Every seeded food has exactly one default portion.
        defaults = await db.execute(
            select(FoodServing.food_id, func.count())
            .where(FoodServing.is_default.is_(True))
            .group_by(FoodServing.food_id)
        )
        assert all(n == 1 for _, n in defaults.all())


async def test_reseeding_is_idempotent_and_restores_edits() -> None:
    async with SessionFactory() as db:
        idli = (
            (await db.execute(select(FoodItem).where(FoodItem.name == "Idli")))
            .unique()
            .scalar_one()
        )
        idli.calories_per_100 = 999  # type: ignore[assignment]
        idli.servings.append(FoodServing(label="stale portion", grams=10))
        await db.commit()

    async with SessionFactory() as db:
        result = await seed_foods(db)
    assert (result.foods_created, result.servings_created, result.servings_removed) == (0, 0, 1)

    async with SessionFactory() as db:
        idli = (
            (await db.execute(select(FoodItem).where(FoodItem.name == "Idli")))
            .unique()
            .scalar_one()
        )
        assert float(idli.calories_per_100) == 128
        assert [s.label for s in idli.servings] == ["1 piece"]
