from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    and_,
    any_,
    case,
    delete,
    func,
    literal,
    or_,
    select,
    text,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import DietType
from app.models.nutrition import FoodCategory, FoodItem, FoodServing, UserFavoriteFood

# Lower than pg_trgm's default (0.6) so small typos like "biryni" still match.
WORD_SIMILARITY_THRESHOLD = 0.45


def visible_to(user_id: UUID) -> ColumnElement[bool]:
    """Global active foods plus the user's own custom foods."""
    return and_(
        FoodItem.is_active.is_(True),
        or_(FoodItem.created_by_user_id.is_(None), FoodItem.created_by_user_id == user_id),
    )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def search(
    db: AsyncSession,
    user_id: UUID,
    query: str | None,
    *,
    category_slug: str | None = None,
    diet_types: Sequence[DietType] | None = None,
    min_protein_per_100: float | None = None,
    max_calories_per_100: float | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[FoodItem], int]:
    conditions: list[ColumnElement[bool]] = [visible_to(user_id)]
    order: list[ColumnElement[object]] = []
    q = (query or "").strip().lower()
    if q:
        await db.execute(
            text(f"SET LOCAL pg_trgm.word_similarity_threshold = {WORD_SIMILARITY_THRESHOLD}")
        )
        pattern = f"%{_escape_like(q)}%"
        conditions.append(
            or_(
                FoodItem.search_text.ilike(pattern, escape="\\"),
                literal(q).op("<%")(FoodItem.search_text),
            )
        )
        name = func.lower(FoodItem.name)
        order = [
            # Exact name or alias first ("dosa" is an alias of Plain dosa), then prefixes.
            case(
                (name == q, 0),
                (literal(q) == any_(FoodItem.aliases), 0),
                (name.startswith(q, autoescape=True), 1),
                else_=2,
            ),
            func.word_similarity(q, FoodItem.search_text).desc(),
        ]
    if category_slug:
        conditions.append(FoodItem.category.has(FoodCategory.slug == category_slug))
    if diet_types:
        conditions.append(FoodItem.diet_type.in_(diet_types))
    if min_protein_per_100 is not None:
        conditions.append(FoodItem.protein_per_100 >= min_protein_per_100)
    if max_calories_per_100 is not None:
        conditions.append(FoodItem.calories_per_100 <= max_calories_per_100)

    base = select(FoodItem).where(*conditions)
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    result = await db.execute(base.order_by(*order, FoodItem.name).limit(limit).offset(offset))
    return list(result.unique().scalars()), total


async def get_visible(db: AsyncSession, user_id: UUID, food_id: UUID) -> FoodItem | None:
    result = await db.execute(select(FoodItem).where(FoodItem.id == food_id, visible_to(user_id)))
    return result.unique().scalar_one_or_none()


async def get_many_visible(
    db: AsyncSession, user_id: UUID, food_ids: Sequence[UUID]
) -> dict[UUID, FoodItem]:
    if not food_ids:
        return {}
    result = await db.execute(
        select(FoodItem).where(FoodItem.id.in_(food_ids), visible_to(user_id))
    )
    return {f.id: f for f in result.unique().scalars()}


async def get_serving(db: AsyncSession, food_id: UUID, serving_id: UUID) -> FoodServing | None:
    result = await db.execute(
        select(FoodServing).where(FoodServing.id == serving_id, FoodServing.food_id == food_id)
    )
    return result.scalar_one_or_none()


async def favorite_ids(db: AsyncSession, user_id: UUID) -> set[UUID]:
    result = await db.execute(
        select(UserFavoriteFood.food_id).where(UserFavoriteFood.user_id == user_id)
    )
    return set(result.scalars())


async def list_favorites(db: AsyncSession, user_id: UUID) -> list[FoodItem]:
    result = await db.execute(
        select(FoodItem)
        .join(UserFavoriteFood, UserFavoriteFood.food_id == FoodItem.id)
        .where(UserFavoriteFood.user_id == user_id, visible_to(user_id))
        .order_by(UserFavoriteFood.created_at.desc())
    )
    return list(result.unique().scalars())


async def add_favorite(db: AsyncSession, user_id: UUID, food_id: UUID) -> None:
    exists = await db.get(UserFavoriteFood, (user_id, food_id))
    if exists is None:
        db.add(UserFavoriteFood(user_id=user_id, food_id=food_id))


async def remove_favorite(db: AsyncSession, user_id: UUID, food_id: UUID) -> None:
    await db.execute(
        delete(UserFavoriteFood).where(
            UserFavoriteFood.user_id == user_id, UserFavoriteFood.food_id == food_id
        )
    )


async def categories(db: AsyncSession) -> list[FoodCategory]:
    result = await db.execute(select(FoodCategory).order_by(FoodCategory.sort_order))
    return list(result.scalars())
