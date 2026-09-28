from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentUser, DbSession, require_entitlement
from app.models.enums import DietType
from app.models.user import User
from app.schemas.common import Envelope, Message, ok
from app.schemas.meal_plans import (
    FollowingOut,
    LogPlannedMeal,
    MealPlanDetail,
    MealPlanSummary,
    SubstitutionIn,
)
from app.schemas.nutrition import FoodLogOut
from app.services import entitlements
from app.services import meal_plan_service as svc

router = APIRouter(prefix="/meal-plans", tags=["meal plans"])
PlanUser = Annotated[User, Depends(require_entitlement(entitlements.MEAL_PLANS))]


@router.get("", response_model=Envelope[list[MealPlanSummary]])
async def list_plans(
    user: CurrentUser, db: DbSession, tag: str | None = None, diet: DietType | None = None
) -> Envelope[list[MealPlanSummary]]:
    """All plans with their computed average day. Premium plans are listed but locked."""
    return ok(await svc.list_plans(db, user, tag, diet))


@router.get("/following", response_model=Envelope[FollowingOut | None])
async def following(user: CurrentUser, db: DbSession) -> Envelope[FollowingOut | None]:
    return ok(await svc.following(db, user))


@router.get("/{slug}", response_model=Envelope[MealPlanDetail])
async def get_plan(slug: str, user: CurrentUser, db: DbSession) -> Envelope[MealPlanDetail]:
    return ok(await svc.get_plan(db, user, slug))


@router.post(
    "/{slug}/follow", status_code=status.HTTP_201_CREATED, response_model=Envelope[FollowingOut]
)
async def follow(slug: str, user: PlanUser, db: DbSession) -> Envelope[FollowingOut]:
    """Premium. Following a new plan replaces the current one."""
    return ok(await svc.follow(db, user, slug))


@router.delete("/following/{following_id}", response_model=Envelope[Message])
async def unfollow(following_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[Message]:
    await svc.unfollow(db, user, following_id)
    return ok(Message(message="Stopped following the plan."))


@router.put(
    "/following/{following_id}/substitutions/{item_id}", response_model=Envelope[FollowingOut]
)
async def substitute(
    following_id: UUID, item_id: UUID, data: SubstitutionIn, user: PlanUser, db: DbSession
) -> Envelope[FollowingOut]:
    """Swap a planned food for another; totals are recalculated from the food database."""
    return ok(await svc.substitute(db, user, following_id, item_id, data))


@router.delete(
    "/following/{following_id}/substitutions/{item_id}", response_model=Envelope[FollowingOut]
)
async def undo_substitution(
    following_id: UUID, item_id: UUID, user: PlanUser, db: DbSession
) -> Envelope[FollowingOut]:
    return ok(await svc.undo_substitution(db, user, following_id, item_id))


@router.post(
    "/following/{following_id}/log",
    status_code=status.HTTP_201_CREATED,
    response_model=Envelope[list[FoodLogOut]],
)
async def log_meal(
    following_id: UUID, data: LogPlannedMeal, user: PlanUser, db: DbSession
) -> Envelope[list[FoodLogOut]]:
    """Adds one planned meal (with swaps) to the diary."""
    return ok(await svc.log_meal(db, user, following_id, data))
