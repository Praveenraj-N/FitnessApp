from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession, ensure_entitlement
from app.models.enums import DietPreference
from app.schemas.common import Envelope, Message, ok
from app.schemas.nutrition import (
    CategoryOut,
    CopyRequest,
    CustomFoodCreate,
    DiaryOut,
    FoodLogCreate,
    FoodLogOut,
    FoodLogUpdate,
    FoodOut,
    FoodPage,
    NutritionAnalytics,
    QuickAddCreate,
    RecentFood,
    SavedMealCreate,
    SavedMealFromDiary,
    SavedMealLog,
    SavedMealOut,
)
from app.services import entitlements
from app.services import nutrition_service as svc

FREE_ANALYTICS_DAYS = 14
router = APIRouter(prefix="/nutrition", tags=["nutrition"])


# --- Foods ------------------------------------------------------------------------------------


@router.get("/foods", response_model=Envelope[FoodPage])
async def search_foods(
    user: CurrentUser,
    db: DbSession,
    q: Annotated[
        str | None, Query(max_length=100, description="Name or alias; typos tolerated.")
    ] = None,
    category: Annotated[str | None, Query(max_length=50)] = None,
    diet: DietPreference | None = None,
    min_protein: Annotated[float | None, Query(ge=0, description="g per 100 g")] = None,
    max_calories: Annotated[float | None, Query(ge=0, description="kcal per 100 g")] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=1000)] = 0,
) -> Envelope[FoodPage]:
    return ok(
        await svc.search_foods(
            db,
            user,
            q,
            category=category,
            diet=diet,
            min_protein=min_protein,
            max_calories=max_calories,
            limit=limit,
            offset=offset,
        )
    )


@router.post("/foods", status_code=status.HTTP_201_CREATED, response_model=Envelope[FoodOut])
async def create_custom_food(
    data: CustomFoodCreate, user: CurrentUser, db: DbSession
) -> Envelope[FoodOut]:
    """A private food only you can see, from the values on a label or recipe."""
    return ok(await svc.create_custom_food(db, user, data))


@router.get("/foods/recent", response_model=Envelope[list[RecentFood]])
async def recent_foods(user: CurrentUser, db: DbSession) -> Envelope[list[RecentFood]]:
    return ok(await svc.recent_foods(db, user, "recent"))


@router.get("/foods/frequent", response_model=Envelope[list[RecentFood]])
async def frequent_foods(user: CurrentUser, db: DbSession) -> Envelope[list[RecentFood]]:
    return ok(await svc.recent_foods(db, user, "frequent"))


@router.get("/foods/favorites", response_model=Envelope[list[FoodOut]])
async def favorite_foods(user: CurrentUser, db: DbSession) -> Envelope[list[FoodOut]]:
    return ok(await svc.favorites(db, user))


@router.get("/foods/{food_id}", response_model=Envelope[FoodOut])
async def get_food(food_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[FoodOut]:
    return ok(await svc.get_food(db, user, food_id))


@router.delete("/foods/{food_id}", response_model=Envelope[Message])
async def delete_custom_food(food_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[Message]:
    await svc.delete_custom_food(db, user, food_id)
    return ok(Message(message="Food removed."))


@router.put("/foods/{food_id}/favorite", response_model=Envelope[Message])
async def add_favorite(food_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[Message]:
    await svc.set_favorite(db, user, food_id, favorite=True)
    return ok(Message(message="Added to favourites."))


@router.delete("/foods/{food_id}/favorite", response_model=Envelope[Message])
async def remove_favorite(food_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[Message]:
    await svc.set_favorite(db, user, food_id, favorite=False)
    return ok(Message(message="Removed from favourites."))


@router.get("/categories", response_model=Envelope[list[CategoryOut]])
async def categories(_user: CurrentUser, db: DbSession) -> Envelope[list[CategoryOut]]:
    return ok(await svc.categories(db))


# --- Diary ------------------------------------------------------------------------------------


@router.get("/diary", response_model=Envelope[DiaryOut])
async def diary(
    user: CurrentUser, db: DbSession, day: Annotated[date, Query(alias="date")]
) -> Envelope[DiaryOut]:
    """One day's entries grouped by meal, with totals, targets and the logging streak."""
    return ok(await svc.diary(db, user, day))


@router.post("/logs", status_code=status.HTTP_201_CREATED, response_model=Envelope[FoodLogOut])
async def log_food(data: FoodLogCreate, user: CurrentUser, db: DbSession) -> Envelope[FoodLogOut]:
    return ok(await svc.log_food(db, user, data))


@router.post(
    "/logs/quick-add", status_code=status.HTTP_201_CREATED, response_model=Envelope[FoodLogOut]
)
async def quick_add(data: QuickAddCreate, user: CurrentUser, db: DbSession) -> Envelope[FoodLogOut]:
    """Calories (and optionally macros) without choosing a food."""
    return ok(await svc.quick_add(db, user, data))


@router.post(
    "/logs/copy", status_code=status.HTTP_201_CREATED, response_model=Envelope[list[FoodLogOut]]
)
async def copy_logs(
    data: CopyRequest, user: CurrentUser, db: DbSession
) -> Envelope[list[FoodLogOut]]:
    return ok(await svc.copy_logs(db, user, data))


@router.patch("/logs/{log_id}", response_model=Envelope[FoodLogOut])
async def update_log(
    log_id: UUID, data: FoodLogUpdate, user: CurrentUser, db: DbSession
) -> Envelope[FoodLogOut]:
    return ok(await svc.update_log(db, user, log_id, data))


@router.delete("/logs/{log_id}", response_model=Envelope[Message])
async def delete_log(log_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[Message]:
    await svc.delete_log(db, user, log_id)
    return ok(Message(message="Entry removed."))


# --- Saved meals ------------------------------------------------------------------------------


@router.get("/saved-meals", response_model=Envelope[list[SavedMealOut]])
async def list_saved_meals(user: CurrentUser, db: DbSession) -> Envelope[list[SavedMealOut]]:
    return ok(await svc.list_saved_meals(db, user))


@router.post(
    "/saved-meals", status_code=status.HTTP_201_CREATED, response_model=Envelope[SavedMealOut]
)
async def create_saved_meal(
    data: SavedMealCreate, user: CurrentUser, db: DbSession
) -> Envelope[SavedMealOut]:
    return ok(await svc.create_saved_meal(db, user, data))


@router.post(
    "/saved-meals/from-diary",
    status_code=status.HTTP_201_CREATED,
    response_model=Envelope[SavedMealOut],
)
async def saved_meal_from_diary(
    data: SavedMealFromDiary, user: CurrentUser, db: DbSession
) -> Envelope[SavedMealOut]:
    return ok(await svc.saved_meal_from_diary(db, user, data))


@router.delete("/saved-meals/{meal_id}", response_model=Envelope[Message])
async def delete_saved_meal(meal_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[Message]:
    await svc.delete_saved_meal(db, user, meal_id)
    return ok(Message(message="Saved meal deleted."))


@router.post(
    "/saved-meals/{meal_id}/log",
    status_code=status.HTTP_201_CREATED,
    response_model=Envelope[list[FoodLogOut]],
)
async def log_saved_meal(
    meal_id: UUID, data: SavedMealLog, user: CurrentUser, db: DbSession
) -> Envelope[list[FoodLogOut]]:
    return ok(await svc.log_saved_meal(db, user, meal_id, data))


# --- Analytics --------------------------------------------------------------------------------


@router.get("/analytics", response_model=Envelope[NutritionAnalytics])
async def analytics(
    user: CurrentUser,
    db: DbSession,
    start: date,
    end: date,
) -> Envelope[NutritionAnalytics]:
    """Daily totals against targets, averages and macro split. Free: up to 14 days;
    Premium: up to 92 days."""
    if (end - start).days + 1 > FREE_ANALYTICS_DAYS:
        await ensure_entitlement(db, user, entitlements.ADVANCED_ANALYTICS)
    return ok(await svc.analytics(db, user, start, end))
