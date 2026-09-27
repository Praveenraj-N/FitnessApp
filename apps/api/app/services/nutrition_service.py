"""Food search, custom foods, the food diary, saved meals and nutrition analytics."""

from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.models.enums import DietPreference, DietType, FoodSource, LogSource, MealType
from app.models.nutrition import (
    FoodItem,
    FoodLog,
    FoodServing,
    SavedMeal,
    SavedMealItem,
)
from app.models.user import User
from app.repositories import food_logs, foods, goals, users
from app.schemas.nutrition import (
    CategoryOut,
    CopyRequest,
    CustomFoodCreate,
    DayTotals,
    DiaryOut,
    FoodLogCreate,
    FoodLogOut,
    FoodLogUpdate,
    FoodOut,
    FoodPage,
    MealGroup,
    NutrientTotals,
    NutritionAnalytics,
    QuickAddCreate,
    RecentFood,
    SavedMealCreate,
    SavedMealFromDiary,
    SavedMealItemOut,
    SavedMealLog,
    SavedMealOut,
    ServingOut,
    Targets,
)
from app.services import achievement_service, streaks
from app.services.nutrition_math import (
    Nutrients,
    per_100_from_serving,
    scale_per_100,
    search_text_for,
)
from app.services.user_service import user_today

MEAL_ORDER = [MealType.BREAKFAST, MealType.LUNCH, MealType.DINNER, MealType.SNACK]
# Diary dates accepted relative to the user's today.
MAX_PAST_DAYS = 730
MAX_FUTURE_DAYS = 7
MAX_ANALYTICS_DAYS = 92

_ALLOWED_DIETS: dict[DietPreference, list[DietType]] = {
    DietPreference.VEGAN: [DietType.VEGAN],
    DietPreference.VEGETARIAN: [DietType.VEGAN, DietType.VEG],
    DietPreference.EGGETARIAN: [DietType.VEGAN, DietType.VEG, DietType.EGG],
}


# --- Conversions -----------------------------------------------------------------------------


def food_out(food: FoodItem, favorites: set[UUID]) -> FoodOut:
    return FoodOut(
        id=food.id,
        name=food.name,
        aliases=food.aliases,
        category=CategoryOut.model_validate(food.category) if food.category else None,
        cuisine=food.cuisine,
        diet_type=food.diet_type,
        calories_per_100=float(food.calories_per_100),
        protein_per_100=float(food.protein_per_100),
        carbs_per_100=float(food.carbs_per_100),
        fat_per_100=float(food.fat_per_100),
        fiber_per_100=_f(food.fiber_per_100),
        sugar_per_100=_f(food.sugar_per_100),
        sodium_mg_per_100=_f(food.sodium_mg_per_100),
        source=food.source,
        source_description=food.source_description,
        verified=food.verified,
        is_custom=food.created_by_user_id is not None,
        is_favorite=food.id in favorites,
        servings=[ServingOut.model_validate(s) for s in food.servings],
    )


def _f(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def log_out(log: FoodLog) -> FoodLogOut:
    return FoodLogOut(
        id=log.id,
        log_date=log.log_date,
        meal_type=log.meal_type,
        meal_label=log.meal_label,
        food_id=log.food_id,
        serving_id=log.serving_id,
        food_name=log.food_name,
        serving_label=log.serving_label,
        quantity=float(log.quantity),
        amount_g=_f(log.amount_g),
        calories=float(log.calories),
        protein_g=float(log.protein_g),
        carbs_g=float(log.carbs_g),
        fat_g=float(log.fat_g),
        fiber_g=_f(log.fiber_g),
        sugar_g=_f(log.sugar_g),
        sodium_mg=_f(log.sodium_mg),
        source=log.source,
        logged_at=log.logged_at,
    )


def _totals(entries: Iterable[FoodLogOut | SavedMealItemOut]) -> NutrientTotals:
    t = NutrientTotals()
    for e in entries:
        t.calories += e.calories
        t.protein_g += e.protein_g
        t.carbs_g += e.carbs_g
        t.fat_g += e.fat_g
        if isinstance(e, FoodLogOut):
            t.fiber_g += e.fiber_g or 0
            t.sugar_g += e.sugar_g or 0
            t.sodium_mg += e.sodium_mg or 0
    for field in NutrientTotals.model_fields:
        setattr(t, field, round(getattr(t, field), 1))
    return t


def _nutrients(food: FoodItem, grams: Decimal) -> Nutrients:
    return scale_per_100(
        grams,
        calories=food.calories_per_100,
        protein=food.protein_per_100,
        carbs=food.carbs_per_100,
        fat=food.fat_per_100,
        fiber=food.fiber_per_100,
        sugar=food.sugar_per_100,
        sodium_mg=food.sodium_mg_per_100,
    )


def _portion(serving: FoodServing | None, quantity: Decimal) -> tuple[Decimal, str | None]:
    """Grams eaten and a label for the portion."""
    if serving is None:
        return quantity, None
    return (serving.grams * quantity).quantize(Decimal("0.1")), serving.label


def _apply(log: FoodLog, food: FoodItem, serving: FoodServing | None, quantity: Decimal) -> None:
    grams, label = _portion(serving, quantity)
    n = _nutrients(food, grams)
    log.food_id = food.id
    log.food_name = food.name
    log.serving_id = serving.id if serving else None
    log.serving_label = label
    log.quantity = quantity
    log.amount_g = grams
    log.calories = n.calories
    log.protein_g = n.protein_g
    log.carbs_g = n.carbs_g
    log.fat_g = n.fat_g
    log.fiber_g = n.fiber_g
    log.sugar_g = n.sugar_g
    log.sodium_mg = n.sodium_mg


async def _food_achievements(db: AsyncSession, user: User) -> None:
    await achievement_service.evaluate(db, user, achievement_service.FOOD_METRICS)


# --- Guards -----------------------------------------------------------------------------------


async def _today(db: AsyncSession, user: User) -> date:
    return user_today(await users.get_profile(db, user.id))


def _check_date(day: date, today: date) -> None:
    if day < today - timedelta(days=MAX_PAST_DAYS) or day > today + timedelta(days=MAX_FUTURE_DAYS):
        raise AppError(
            "INVALID_DATE",
            f"Choose a date within the last {MAX_PAST_DAYS // 365} years or the next week.",
            422,
            details=[{"field": "log_date", "issue": "out of range"}],
        )


async def _food_and_serving(
    db: AsyncSession, user: User, food_id: UUID, serving_id: UUID | None
) -> tuple[FoodItem, FoodServing | None]:
    food = await foods.get_visible(db, user.id, food_id)
    if food is None:
        raise not_found("Food not found.")
    serving = None
    if serving_id is not None:
        serving = await foods.get_serving(db, food.id, serving_id)
        if serving is None:
            raise AppError(
                "INVALID_FOOD_ENTRY",
                "That serving doesn't belong to this food.",
                422,
                details=[{"field": "serving_id", "issue": "not a serving of this food"}],
            )
    return food, serving


# --- Foods ------------------------------------------------------------------------------------


async def search_foods(
    db: AsyncSession,
    user: User,
    query: str | None,
    *,
    category: str | None,
    diet: DietPreference | None,
    min_protein: float | None,
    max_calories: float | None,
    limit: int,
    offset: int,
) -> FoodPage:
    items, total = await foods.search(
        db,
        user.id,
        query,
        category_slug=category,
        diet_types=_ALLOWED_DIETS.get(diet) if diet else None,
        min_protein_per_100=min_protein,
        max_calories_per_100=max_calories,
        limit=limit,
        offset=offset,
    )
    favorites = await foods.favorite_ids(db, user.id)
    return FoodPage(items=[food_out(f, favorites) for f in items], total=total)


async def get_food(db: AsyncSession, user: User, food_id: UUID) -> FoodOut:
    food = await foods.get_visible(db, user.id, food_id)
    if food is None:
        raise not_found("Food not found.")
    return food_out(food, await foods.favorite_ids(db, user.id))


async def categories(db: AsyncSession) -> list[CategoryOut]:
    return [CategoryOut.model_validate(c) for c in await foods.categories(db)]


async def create_custom_food(db: AsyncSession, user: User, data: CustomFoodCreate) -> FoodOut:
    g = data.serving_grams
    food = FoodItem(
        name=data.name,
        aliases=[],
        search_text=search_text_for(data.name, []),
        diet_type=data.diet_type,
        calories_per_100=per_100_from_serving(data.calories, g),
        protein_per_100=per_100_from_serving(data.protein_g, g),
        carbs_per_100=per_100_from_serving(data.carbs_g, g),
        fat_per_100=per_100_from_serving(data.fat_g, g),
        fiber_per_100=per_100_from_serving(data.fiber_g, g),
        sugar_per_100=per_100_from_serving(data.sugar_g, g),
        sodium_mg_per_100=per_100_from_serving(data.sodium_mg, g),
        source=FoodSource.USER,
        source_description="Added by you",
        verified=False,
        created_by_user_id=user.id,
        servings=[FoodServing(label=data.serving_label, grams=g, is_default=True, sort_order=0)],
    )
    db.add(food)
    await db.commit()
    await db.refresh(food, ["servings", "category"])
    return food_out(food, set())


async def delete_custom_food(db: AsyncSession, user: User, food_id: UUID) -> None:
    food = await foods.get_visible(db, user.id, food_id)
    if food is None or food.created_by_user_id != user.id:
        raise not_found("Food not found.")
    # Hidden rather than deleted: diary entries keep their snapshot either way.
    food.is_active = False
    await db.commit()


async def set_favorite(db: AsyncSession, user: User, food_id: UUID, favorite: bool) -> None:
    if await foods.get_visible(db, user.id, food_id) is None:
        raise not_found("Food not found.")
    if favorite:
        await foods.add_favorite(db, user.id, food_id)
    else:
        await foods.remove_favorite(db, user.id, food_id)
    await db.commit()


async def favorites(db: AsyncSession, user: User) -> list[FoodOut]:
    items = await foods.list_favorites(db, user.id)
    ids = {f.id for f in items}
    return [food_out(f, ids) for f in items]


async def recent_foods(
    db: AsyncSession, user: User, order: str, limit: int = 20
) -> list[RecentFood]:
    window = 3650 if order == "recent" else 60
    since = await _today(db, user) - timedelta(days=window)
    rows = await food_logs.usage(db, user.id, since, order=order, limit=limit)
    found = await foods.get_many_visible(db, user.id, [r.food_id for r in rows])
    favs = await foods.favorite_ids(db, user.id)
    return [
        RecentFood(
            food=food_out(found[r.food_id], favs),
            serving_id=r.serving_id,
            quantity=r.quantity,
            meal_type=r.meal_type,
            last_logged_at=r.last_logged_at,
            times_logged=r.times_logged,
        )
        for r in rows
        if r.food_id in found
    ]


# --- Diary ------------------------------------------------------------------------------------


async def _targets(db: AsyncSession, user: User, day: date) -> Targets | None:
    goal = await goals.current(db, user.id, day)
    if goal is None:
        return None
    return Targets(
        calories=goal.target_calories,
        protein_g=float(goal.protein_g),
        carbs_g=float(goal.carbs_g),
        fat_g=float(goal.fat_g),
        fiber_g=float(goal.fiber_g),
    )


async def logging_streak(db: AsyncSession, user: User, today: date) -> int:
    return await streaks.food_logging_streak(db, user.id, today)


async def diary(db: AsyncSession, user: User, day: date) -> DiaryOut:
    today = await _today(db, user)
    entries = [log_out(e) for e in await food_logs.for_day(db, user.id, day)]
    meals = [
        MealGroup(
            meal_type=meal,
            entries=[e for e in entries if e.meal_type is meal],
            totals=_totals(e for e in entries if e.meal_type is meal),
        )
        for meal in MEAL_ORDER
    ]
    return DiaryOut(
        date=day,
        meals=meals,
        totals=_totals(entries),
        targets=await _targets(db, user, day),
        logging_streak=await logging_streak(db, user, today),
    )


async def log_food(db: AsyncSession, user: User, data: FoodLogCreate) -> FoodLogOut:
    _check_date(data.log_date, await _today(db, user))
    food, serving = await _food_and_serving(db, user, data.food_id, data.serving_id)
    log = FoodLog(
        user_id=user.id,
        log_date=data.log_date,
        meal_type=data.meal_type,
        meal_label=data.meal_label,
        source=LogSource.MANUAL,
        logged_at=datetime.now(UTC),
    )
    _apply(log, food, serving, data.quantity)
    db.add(log)
    await db.commit()
    await _food_achievements(db, user)
    return log_out(log)


async def quick_add(db: AsyncSession, user: User, data: QuickAddCreate) -> FoodLogOut:
    _check_date(data.log_date, await _today(db, user))
    log = FoodLog(
        user_id=user.id,
        log_date=data.log_date,
        meal_type=data.meal_type,
        food_name=data.name.strip(),
        quantity=Decimal(1),
        calories=data.calories,
        protein_g=data.protein_g,
        carbs_g=data.carbs_g,
        fat_g=data.fat_g,
        source=LogSource.QUICK_ADD,
        logged_at=datetime.now(UTC),
    )
    db.add(log)
    await db.commit()
    await _food_achievements(db, user)
    return log_out(log)


async def update_log(db: AsyncSession, user: User, log_id: UUID, data: FoodLogUpdate) -> FoodLogOut:
    log = await food_logs.get_owned(db, user.id, log_id)
    if log is None:
        raise not_found("Diary entry not found.")
    changed = data.model_fields_set
    if "log_date" in changed and data.log_date is not None:
        _check_date(data.log_date, await _today(db, user))
        log.log_date = data.log_date
    if "meal_type" in changed and data.meal_type is not None:
        log.meal_type = data.meal_type
    if "meal_label" in changed:
        log.meal_label = data.meal_label

    if changed & {"serving_id", "quantity"}:
        if log.food_id is None:
            # Quick-add entries have no food to recalculate from; scale by quantity instead.
            raise AppError(
                "INVALID_FOOD_ENTRY",
                "Quick-add entries can't change portion. Delete and add it again.",
                422,
            )
        serving_id = data.serving_id if "serving_id" in changed else log.serving_id
        food, serving = await _food_and_serving(db, user, log.food_id, serving_id)
        quantity = data.quantity if data.quantity is not None else log.quantity
        if serving is None and "serving_id" in changed and data.quantity is None:
            quantity = log.amount_g or quantity  # switching to grams keeps the same amount
        if serving is not None and quantity > Decimal(50):
            raise AppError("VALIDATION_ERROR", "Use at most 50 servings.", 422)
        _apply(log, food, serving, quantity)
    await db.commit()
    return log_out(log)


async def delete_log(db: AsyncSession, user: User, log_id: UUID) -> None:
    log = await food_logs.get_owned(db, user.id, log_id)
    if log is None:
        raise not_found("Diary entry not found.")
    await db.delete(log)
    await db.commit()


def _clone(log: FoodLog, day: date, meal: MealType, source: LogSource) -> FoodLog:
    return FoodLog(
        user_id=log.user_id,
        log_date=day,
        meal_type=meal,
        meal_label=log.meal_label,
        food_id=log.food_id,
        serving_id=log.serving_id,
        food_name=log.food_name,
        serving_label=log.serving_label,
        quantity=log.quantity,
        amount_g=log.amount_g,
        calories=log.calories,
        protein_g=log.protein_g,
        carbs_g=log.carbs_g,
        fat_g=log.fat_g,
        fiber_g=log.fiber_g,
        sugar_g=log.sugar_g,
        sodium_mg=log.sodium_mg,
        source=source,
        logged_at=datetime.now(UTC),
    )


async def copy_logs(db: AsyncSession, user: User, data: CopyRequest) -> list[FoodLogOut]:
    """e.g. "Repeat yesterday's breakfast". Copies the snapshot values as they were logged."""
    _check_date(data.to_date, await _today(db, user))
    source = await food_logs.for_meal(db, user.id, data.from_date, data.meal_type)
    if not source:
        raise AppError("NOTHING_TO_COPY", "There's nothing logged for that meal.", 404)
    copies = [
        _clone(log, data.to_date, data.to_meal_type or log.meal_type, LogSource.COPY)
        for log in source
    ]
    db.add_all(copies)
    await db.commit()
    await _food_achievements(db, user)
    return [log_out(c) for c in copies]


# --- Saved meals ------------------------------------------------------------------------------


def _saved_meal_out(meal: SavedMeal) -> SavedMealOut:
    items = []
    for item in meal.items:
        serving = next((s for s in item.food.servings if s.id == item.serving_id), None)
        grams, label = _portion(serving, item.quantity)
        n = _nutrients(item.food, grams)
        items.append(
            SavedMealItemOut(
                id=item.id,
                food_id=item.food_id,
                food_name=item.food.name,
                serving_id=item.serving_id,
                serving_label=label,
                quantity=float(item.quantity),
                calories=float(n.calories),
                protein_g=float(n.protein_g),
                carbs_g=float(n.carbs_g),
                fat_g=float(n.fat_g),
            )
        )
    return SavedMealOut(
        id=meal.id,
        name=meal.name,
        default_meal_type=meal.default_meal_type,
        items=items,
        totals=_totals(items),
    )


async def _owned_meal(db: AsyncSession, user: User, meal_id: UUID) -> SavedMeal:
    # populate_existing: reload items with their foods even if the meal is already in the session.
    result = await db.execute(
        select(SavedMeal)
        .where(SavedMeal.id == meal_id, SavedMeal.user_id == user.id)
        .execution_options(populate_existing=True)
    )
    meal = result.scalar_one_or_none()
    if meal is None:
        raise not_found("Saved meal not found.")
    return meal


async def list_saved_meals(db: AsyncSession, user: User) -> list[SavedMealOut]:
    result = await db.execute(
        select(SavedMeal).where(SavedMeal.user_id == user.id).order_by(SavedMeal.name)
    )
    return [_saved_meal_out(m) for m in result.scalars()]


async def create_saved_meal(db: AsyncSession, user: User, data: SavedMealCreate) -> SavedMealOut:
    meal = SavedMeal(
        user_id=user.id, name=data.name.strip(), default_meal_type=data.default_meal_type
    )
    for position, item in enumerate(data.items):
        food, serving = await _food_and_serving(db, user, item.food_id, item.serving_id)
        meal.items.append(
            SavedMealItem(
                food_id=food.id,
                serving_id=serving.id if serving else None,
                quantity=item.quantity,
                position=position,
            )
        )
    db.add(meal)
    await db.commit()
    return _saved_meal_out(await _owned_meal(db, user, meal.id))


async def saved_meal_from_diary(
    db: AsyncSession, user: User, data: SavedMealFromDiary
) -> SavedMealOut:
    entries = [
        e for e in await food_logs.for_meal(db, user.id, data.log_date, data.meal_type) if e.food_id
    ]
    if not entries:
        raise AppError(
            "NOTHING_TO_SAVE",
            "Log some foods in that meal first (quick-add entries can't be saved).",
            404,
        )
    return await create_saved_meal(
        db,
        user,
        SavedMealCreate(
            name=data.name,
            default_meal_type=data.meal_type,
            items=[
                {"food_id": e.food_id, "serving_id": e.serving_id, "quantity": e.quantity}
                for e in entries
            ],
        ),
    )


async def delete_saved_meal(db: AsyncSession, user: User, meal_id: UUID) -> None:
    await db.delete(await _owned_meal(db, user, meal_id))
    await db.commit()


async def log_saved_meal(
    db: AsyncSession, user: User, meal_id: UUID, data: SavedMealLog
) -> list[FoodLogOut]:
    _check_date(data.log_date, await _today(db, user))
    meal = await _owned_meal(db, user, meal_id)
    logs = []
    for item in meal.items:
        serving = next((s for s in item.food.servings if s.id == item.serving_id), None)
        log = FoodLog(
            user_id=user.id,
            log_date=data.log_date,
            meal_type=data.meal_type,
            source=LogSource.SAVED_MEAL,
            logged_at=datetime.now(UTC),
        )
        _apply(log, item.food, serving, item.quantity)
        logs.append(log)
    db.add_all(logs)
    await db.commit()
    await _food_achievements(db, user)
    return [log_out(log) for log in logs]


# --- Analytics --------------------------------------------------------------------------------


async def analytics(db: AsyncSession, user: User, start: date, end: date) -> NutritionAnalytics:
    if end < start or (end - start).days >= MAX_ANALYTICS_DAYS:
        raise AppError("INVALID_DATE", f"Choose a range of 1 to {MAX_ANALYTICS_DAYS} days.", 422)
    rows = {r.day: r for r in await food_logs.daily_totals(db, user.id, start, end)}
    days: list[DayTotals] = []
    day = start
    while day <= end:
        target = await goals.current(db, user.id, day)
        r = rows.get(day)
        days.append(
            DayTotals(
                date=day,
                calories=r.calories if r else 0,
                protein_g=r.protein_g if r else 0,
                carbs_g=r.carbs_g if r else 0,
                fat_g=r.fat_g if r else 0,
                fiber_g=r.fiber_g if r else 0,
                target_calories=target.target_calories if target else None,
                target_protein_g=float(target.protein_g) if target else None,
            )
        )
        day += timedelta(days=1)

    logged = [d for d in days if d.date in rows]
    n = len(logged) or 1
    average = NutrientTotals(
        calories=round(sum(d.calories for d in logged) / n, 1),
        protein_g=round(sum(d.protein_g for d in logged) / n, 1),
        carbs_g=round(sum(d.carbs_g for d in logged) / n, 1),
        fat_g=round(sum(d.fat_g for d in logged) / n, 1),
        fiber_g=round(sum(d.fiber_g for d in logged) / n, 1),
    )
    macro_kcal = {
        "protein": sum(d.protein_g for d in logged) * 4,
        "carbs": sum(d.carbs_g for d in logged) * 4,
        "fat": sum(d.fat_g for d in logged) * 9,
    }
    macro_total = sum(macro_kcal.values())
    return NutritionAnalytics(
        start=start,
        end=end,
        days=days,
        days_logged=len(logged),
        average=average,
        protein_target_days=sum(
            1 for d in logged if d.target_protein_g and d.protein_g >= d.target_protein_g
        ),
        calorie_target_days=sum(
            1
            for d in logged
            if d.target_calories and abs(d.calories - d.target_calories) <= 0.1 * d.target_calories
        ),
        macro_split={
            k: round(v * 100 / macro_total, 1) if macro_total else 0.0
            for k, v in macro_kcal.items()
        },
    )
