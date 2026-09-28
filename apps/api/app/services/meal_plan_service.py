"""Indian meal plans built from our food database: browse, follow, swap foods, log a meal.

Every number shown is computed from `food_items` for the planned portion; nothing is typed in.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.models.enums import DietType, LogSource, MealType
from app.models.meal_plans import (
    MealPlan,
    MealPlanDay,
    MealPlanItem,
    UserMealPlan,
    UserMealPlanSubstitution,
)
from app.models.nutrition import FoodItem, FoodLog, FoodServing
from app.models.user import User
from app.schemas.meal_plans import (
    FollowingOut,
    LogPlannedMeal,
    MacroTotals,
    MealPlanDayOut,
    MealPlanDetail,
    MealPlanItemOut,
    MealPlanSummary,
    PlanFood,
    SubstitutionIn,
)
from app.schemas.nutrition import FoodLogOut
from app.services import entitlements, nutrition_service

SEED_FILE = Path(__file__).resolve().parents[2] / "seeds" / "meal_plans.yaml"
WEEK = 7
MEAL_ORDER = {MealType.BREAKFAST: 0, MealType.LUNCH: 1, MealType.SNACK: 2, MealType.DINNER: 3}


class SeedError(ValueError):
    pass


# --- Seeding ----------------------------------------------------------------------------------


async def _food(db: AsyncSession, name: str) -> FoodItem:
    food = (
        (
            await db.execute(
                select(FoodItem).where(FoodItem.name == name, FoodItem.created_by_user_id.is_(None))
            )
        )
        .unique()
        .scalar_one_or_none()
    )
    if food is None:
        raise SeedError(f"Meal plan food not in the database: {name!r}")
    return food


def _serving(food: FoodItem, label: str) -> FoodServing:
    serving = next((s for s in food.servings if s.label == label), None)
    if serving is None:
        options = ", ".join(repr(s.label) for s in food.servings)
        raise SeedError(f"{food.name!r} has no serving {label!r} (has {options})")
    return serving


async def seed_meal_plans(db: AsyncSession) -> int:
    """Creates plans that don't exist yet. Existing plans keep their days so the people
    following them keep their swaps; change a plan by giving it a new slug."""
    rows = yaml.safe_load(SEED_FILE.read_text(encoding="utf-8"))
    existing = {p.slug for p in (await db.execute(select(MealPlan))).scalars()}
    created = 0
    for row in rows:
        if row["slug"] in existing:
            continue
        plan = MealPlan(
            slug=row["slug"],
            name=row["name"],
            description=" ".join(row["description"].split()),
            tags=row.get("tags", []),
            diet_type=DietType(row["diet_type"]),
            is_premium=row.get("is_premium", True),
            sort_order=row.get("sort_order", 0),
            target_calories=0,
        )
        menus = row["days"]
        day_calories = []
        for index in range(WEEK):
            day = MealPlanDay(day_index=index)
            kcal = Decimal(0)
            for position, item in enumerate(menus[index % len(menus)]):
                food = await _food(db, item["food"])
                serving = _serving(food, item["serving"]) if "serving" in item else None
                quantity = Decimal(str(item["qty"] if serving else item["grams"]))
                grams, _ = nutrition_service._portion(serving, quantity)
                kcal += nutrition_service._nutrients(food, grams).calories
                day.items.append(
                    MealPlanItem(
                        meal_type=MealType(item["meal"]),
                        food_id=food.id,
                        serving_id=serving.id if serving else None,
                        quantity=quantity,
                        position=position,
                    )
                )
            plan.days.append(day)
            day_calories.append(kcal)
        plan.target_calories = round(sum(day_calories) / len(day_calories))
        db.add(plan)
        created += 1
    await db.commit()
    return created


# --- Reading ----------------------------------------------------------------------------------


def _totals(items: list[MealPlanItemOut]) -> MacroTotals:
    t = MacroTotals()
    for i in items:
        t.calories += i.calories
        t.protein_g += i.protein_g
        t.carbs_g += i.carbs_g
        t.fat_g += i.fat_g
    return MacroTotals(**{k: round(v, 1) for k, v in t.model_dump().items()})


def _item_out(
    item: MealPlanItem, swap: UserMealPlanSubstitution | None, swap_food: FoodItem | None
) -> MealPlanItemOut:
    food = swap_food if swap and swap_food else item.food
    serving = (
        next((s for s in food.servings if s.id == swap.serving_id), None)
        if swap and swap_food
        else item.serving
    )
    quantity = swap.quantity if swap and swap_food else item.quantity
    grams, label = nutrition_service._portion(serving, quantity)
    n = nutrition_service._nutrients(food, grams)
    return MealPlanItemOut(
        id=item.id,
        meal_type=item.meal_type,
        food=PlanFood(id=food.id, name=food.name),
        serving_label=label,
        quantity=float(quantity),
        grams=float(grams),
        calories=float(n.calories),
        protein_g=float(n.protein_g),
        carbs_g=float(n.carbs_g),
        fat_g=float(n.fat_g),
        swapped_from=item.food.name if swap and swap_food else None,
    )


async def _detail(
    db: AsyncSession,
    plan: MealPlan,
    locked: bool,
    swaps: list[UserMealPlanSubstitution] | None = None,
) -> MealPlanDetail:
    by_item = {s.meal_plan_item_id: s for s in swaps or []}
    swap_foods: dict[UUID, FoodItem] = {}
    if by_item:
        rows = (
            (
                await db.execute(
                    select(FoodItem).where(FoodItem.id.in_({s.food_id for s in by_item.values()}))
                )
            )
            .unique()
            .scalars()
        )
        swap_foods = {f.id: f for f in rows}
    days = []
    for day in plan.days:
        items = sorted(day.items, key=lambda i: (MEAL_ORDER.get(i.meal_type, 9), i.position))
        out = [
            _item_out(
                i,
                by_item.get(i.id),
                swap_foods.get(by_item[i.id].food_id) if i.id in by_item else None,
            )
            for i in items
        ]
        days.append(MealPlanDayOut(day_index=day.day_index, items=out, totals=_totals(out)))
    average = MacroTotals(
        **{
            k: round(sum(getattr(d.totals, k) for d in days) / max(1, len(days)), 1)
            for k in MacroTotals.model_fields
        }
    )
    return MealPlanDetail(plan=_summary(plan, locked, average), days=days)


def _summary(plan: MealPlan, locked: bool, average: MacroTotals) -> MealPlanSummary:
    return MealPlanSummary(
        slug=plan.slug,
        name=plan.name,
        description=plan.description,
        tags=plan.tags,
        diet_type=plan.diet_type,
        days=len(plan.days),
        average=average,
        is_premium=plan.is_premium,
        locked=locked,
    )


async def list_plans(
    db: AsyncSession, user: User, tag: str | None, diet: DietType | None
) -> list[MealPlanSummary]:
    stmt = select(MealPlan).where(MealPlan.is_published.is_(True)).order_by(MealPlan.sort_order)
    if tag:
        stmt = stmt.where(MealPlan.tags.any(tag))  # type: ignore[arg-type]
    if diet:
        stmt = stmt.where(MealPlan.diet_type == diet)
    premium = await entitlements.has(db, user, entitlements.MEAL_PLANS)
    out = []
    for plan in (await db.execute(stmt)).scalars():
        detail = await _detail(db, plan, locked=plan.is_premium and not premium)
        out.append(detail.plan)
    return out


async def _published(db: AsyncSession, slug: str) -> MealPlan:
    plan = (
        await db.execute(
            select(MealPlan).where(MealPlan.slug == slug, MealPlan.is_published.is_(True))
        )
    ).scalar_one_or_none()
    if plan is None:
        raise not_found("Meal plan not found.")
    return plan


async def get_plan(db: AsyncSession, user: User, slug: str) -> MealPlanDetail:
    plan = await _published(db, slug)
    if plan.is_premium and not await entitlements.has(db, user, entitlements.MEAL_PLANS):
        raise AppError("PREMIUM_REQUIRED", "This meal plan is part of FitTrack Premium.", 403)
    return await _detail(db, plan, locked=False)


# --- Following --------------------------------------------------------------------------------


async def _active(db: AsyncSession, user: User) -> UserMealPlan | None:
    return (
        (
            await db.execute(
                select(UserMealPlan).where(
                    UserMealPlan.user_id == user.id, UserMealPlan.is_active.is_(True)
                )
            )
        )
        .unique()
        .scalar_one_or_none()
    )


async def _owned_following(db: AsyncSession, user: User, following_id: UUID) -> UserMealPlan:
    row = await db.get(UserMealPlan, following_id)
    if row is None or row.user_id != user.id or not row.is_active:
        raise not_found("You're not following that plan.")
    return row


async def _following_out(db: AsyncSession, row: UserMealPlan, today: date) -> FollowingOut:
    await db.refresh(row, ["substitutions"])
    return FollowingOut(
        id=row.id,
        started_on=row.started_on,
        today_index=(today - row.started_on).days % WEEK,
        detail=await _detail(db, row.plan, locked=False, swaps=list(row.substitutions)),
    )


async def following(db: AsyncSession, user: User) -> FollowingOut | None:
    row = await _active(db, user)
    if row is None:
        return None
    return await _following_out(db, row, await nutrition_service._today(db, user))


async def follow(db: AsyncSession, user: User, slug: str) -> FollowingOut:
    plan = await _published(db, slug)
    today = await nutrition_service._today(db, user)
    current = await _active(db, user)
    if current is not None:
        if current.meal_plan_id == plan.id:
            return await _following_out(db, current, today)
        current.is_active = False
        await db.flush()
    row = UserMealPlan(user_id=user.id, meal_plan_id=plan.id, started_on=today, is_active=True)
    db.add(row)
    await db.commit()
    row = await _owned_following(db, user, row.id)
    return await _following_out(db, row, today)


async def unfollow(db: AsyncSession, user: User, following_id: UUID) -> None:
    row = await _owned_following(db, user, following_id)
    row.is_active = False
    await db.commit()


async def _plan_item(db: AsyncSession, row: UserMealPlan, item_id: UUID) -> MealPlanItem:
    item = await db.get(MealPlanItem, item_id)
    if item is None:
        raise not_found("Item not found.")
    day = await db.get(MealPlanDay, item.meal_plan_day_id)
    if day is None or day.meal_plan_id != row.meal_plan_id:
        raise not_found("Item not found.")
    return item


async def substitute(
    db: AsyncSession, user: User, following_id: UUID, item_id: UUID, data: SubstitutionIn
) -> FollowingOut:
    row = await _owned_following(db, user, following_id)
    await _plan_item(db, row, item_id)
    food, serving = await nutrition_service._food_and_serving(
        db, user, data.food_id, data.serving_id
    )
    existing = (
        await db.execute(
            select(UserMealPlanSubstitution).where(
                UserMealPlanSubstitution.user_meal_plan_id == row.id,
                UserMealPlanSubstitution.meal_plan_item_id == item_id,
            )
        )
    ).scalar_one_or_none()
    swap = existing or UserMealPlanSubstitution(user_meal_plan_id=row.id, meal_plan_item_id=item_id)
    swap.food_id, swap.serving_id, swap.quantity = (
        food.id,
        serving.id if serving else None,
        data.quantity,
    )
    db.add(swap)
    await db.commit()
    return await _following_out(db, row, await nutrition_service._today(db, user))


async def undo_substitution(
    db: AsyncSession, user: User, following_id: UUID, item_id: UUID
) -> FollowingOut:
    row = await _owned_following(db, user, following_id)
    swap = (
        await db.execute(
            select(UserMealPlanSubstitution).where(
                UserMealPlanSubstitution.user_meal_plan_id == row.id,
                UserMealPlanSubstitution.meal_plan_item_id == item_id,
            )
        )
    ).scalar_one_or_none()
    if swap is not None:
        await db.delete(swap)
        await db.commit()
    return await _following_out(db, row, await nutrition_service._today(db, user))


async def log_meal(
    db: AsyncSession, user: User, following_id: UUID, data: LogPlannedMeal
) -> list[FoodLogOut]:
    row = await _owned_following(db, user, following_id)
    nutrition_service._check_date(data.log_date, await nutrition_service._today(db, user))
    out = await _following_out(db, row, data.log_date)
    day = next(d for d in out.detail.days if d.day_index == data.day_index)
    items = [i for i in day.items if i.meal_type == data.meal_type]
    if not items:
        raise AppError("VALIDATION_ERROR", "That meal has nothing planned.", 422)
    plan_items = {
        i.id: i
        for i in (
            await db.execute(select(MealPlanItem).where(MealPlanItem.id.in_([i.id for i in items])))
        )
        .unique()
        .scalars()
    }
    swaps = {s.meal_plan_item_id: s for s in row.substitutions}
    now = datetime.now(UTC)
    logs = []
    for shown in items:
        swap = swaps.get(shown.id)
        base = plan_items[shown.id]
        food_id, serving_id, quantity = (
            (swap.food_id, swap.serving_id, swap.quantity)
            if swap
            else (base.food_id, base.serving_id, base.quantity)
        )
        food, serving = await nutrition_service._food_and_serving(db, user, food_id, serving_id)
        log = FoodLog(
            user_id=user.id,
            log_date=data.log_date,
            meal_type=data.meal_type,
            source=LogSource.MEAL_PLAN,
            logged_at=now,
        )
        nutrition_service._apply(log, food, serving, quantity)
        db.add(log)
        logs.append(log)
    await db.commit()
    await nutrition_service._food_achievements(db, user)
    return [nutrition_service.log_out(log) for log in logs]
