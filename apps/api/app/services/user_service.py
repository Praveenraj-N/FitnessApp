from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.models.enums import GoalSource
from app.models.goal import Goal
from app.models.user import User, UserProfile
from app.repositories import goals, sessions, users
from app.schemas.user import (
    BmiOut,
    BmrOut,
    GoalCreate,
    GoalOut,
    GoalResult,
    MeOut,
    MetricsOut,
    ProfileIn,
    ProfileOut,
    SessionOut,
    TargetsOut,
    TdeeOut,
    UserOut,
    UserUpdate,
)
from app.services import audit_service, calculations
from app.services.audit_service import RequestContext

METRICS_DISCLAIMER = (
    "These numbers are estimates for general fitness tracking, not a medical assessment. "
    "Adjust your targets as you learn how your body responds."
)


def user_today(profile: UserProfile | None) -> date:
    tz = ZoneInfo(profile.timezone) if profile else UTC
    return datetime.now(tz).date()


async def get_me(db: AsyncSession, user: User) -> MeOut:
    profile = await users.get_profile(db, user.id)
    goal = await goals.current(db, user.id, user_today(profile))
    return MeOut(
        user=UserOut.model_validate(user),
        profile=ProfileOut.model_validate(profile) if profile else None,
        current_goal=GoalOut.model_validate(goal) if goal else None,
        onboarding_complete=bool(profile and profile.onboarding_completed_at),
    )


async def update_user(
    db: AsyncSession, ctx: RequestContext, user: User, data: UserUpdate
) -> UserOut:
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"] is not None:
        user.name = changes["name"].strip()
    if "phone" in changes:
        new_phone = changes["phone"] or None
        if new_phone != user.phone:
            user.phone = new_phone
            user.phone_verified_at = None
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError("PHONE_IN_USE", "This phone number is already in use.", 409) from exc
    audit_service.record(
        db, "user.updated", ctx, actor_user_id=user.id, metadata={"fields": sorted(changes)}
    )
    await db.commit()
    return UserOut.model_validate(user)


async def get_profile(db: AsyncSession, user: User) -> ProfileOut:
    profile = await users.get_profile(db, user.id)
    if profile is None:
        raise not_found("Profile not created yet.")
    return ProfileOut.model_validate(profile)


async def upsert_profile(db: AsyncSession, user: User, data: ProfileIn) -> ProfileOut:
    profile = await users.get_profile(db, user.id)
    values = data.model_dump()
    if profile is None:
        profile = UserProfile(user_id=user.id, **values)
        db.add(profile)
    else:
        for field, value in values.items():
            setattr(profile, field, value)
    await db.commit()
    await db.refresh(profile)
    return ProfileOut.model_validate(profile)


def compute_metrics(profile: UserProfile, on: date) -> MetricsOut:
    weight = float(profile.weight_kg)
    height = float(profile.height_cm)
    age = calculations.age_on(profile.date_of_birth, on)
    bmi = calculations.bmi(weight, height)
    bmr = calculations.bmr_mifflin_st_jeor(weight, height, age, profile.sex_for_calculation)
    tdee = calculations.tdee(bmr.bmr, profile.activity_level)
    targets = calculations.suggested_targets(tdee, bmr.bmr, profile.fitness_goal, weight)
    factor = calculations.ACTIVITY_FACTORS[profile.activity_level]
    return MetricsOut(
        age=age,
        bmi=BmiOut(bmi=bmi.bmi, category=bmi.category, explanation=bmi.explanation),
        bmr=BmrOut(bmr=bmr.bmr, precise=bmr.precise, explanation=bmr.explanation),
        tdee=TdeeOut(
            tdee=tdee,
            activity_level=profile.activity_level,
            activity_factor=factor,
            explanation=(
                f"Estimated Total Daily Energy Expenditure: BMR x {factor} for your activity "
                "level. This is a starting point; your real needs show up in your weight trend "
                "over a few weeks."
            ),
        ),
        suggested_targets=TargetsOut(
            goal=profile.fitness_goal,
            calories=targets.calories,
            protein_g=targets.protein_g,
            carbs_g=targets.carbs_g,
            fat_g=targets.fat_g,
            fiber_g=targets.fiber_g,
            floor_applied=targets.floor_applied,
            warnings=targets.warnings,
        ),
        disclaimer=METRICS_DISCLAIMER,
    )


async def _require_profile(db: AsyncSession, user: User) -> UserProfile:
    profile = await users.get_profile(db, user.id)
    if profile is None:
        raise AppError("PROFILE_REQUIRED", "Complete your fitness profile first.", 409)
    return profile


async def get_metrics(db: AsyncSession, user: User) -> MetricsOut:
    profile = await _require_profile(db, user)
    return compute_metrics(profile, user_today(profile))


async def create_goal(
    db: AsyncSession, ctx: RequestContext, user: User, data: GoalCreate
) -> GoalResult:
    profile = await _require_profile(db, user)
    today = user_today(profile)
    effective_from = data.effective_from or today
    goal_type = data.goal_type or profile.fitness_goal
    weight = float(profile.weight_kg)
    age = calculations.age_on(profile.date_of_birth, today)
    bmr = calculations.bmr_mifflin_st_jeor(
        weight, float(profile.height_cm), age, profile.sex_for_calculation
    ).bmr

    if data.source is GoalSource.CALCULATED:
        targets = calculations.suggested_targets(
            calculations.tdee(bmr, profile.activity_level), bmr, goal_type, weight
        )
        calories = targets.calories
        protein, carbs, fat, fiber = (
            targets.protein_g,
            targets.carbs_g,
            targets.fat_g,
            targets.fiber_g,
        )
        warnings = targets.warnings
    else:
        assert data.target_calories is not None  # enforced by GoalCreate
        calories = data.target_calories
        defaults = calculations.targets_for_calories(calories, goal_type, weight)
        protein = float(data.protein_g) if data.protein_g is not None else defaults.protein_g
        carbs = float(data.carbs_g) if data.carbs_g is not None else defaults.carbs_g
        fat = float(data.fat_g) if data.fat_g is not None else defaults.fat_g
        fiber = float(data.fiber_g) if data.fiber_g is not None else defaults.fiber_g
        warnings = calculations.manual_target_warnings(calories, bmr)

    goal = await goals.get_for_date(db, user.id, effective_from)
    if goal is None:
        goal = Goal(user_id=user.id, effective_from=effective_from)
        db.add(goal)
    goal.goal_type = goal_type
    goal.target_calories = calories
    goal.protein_g = Decimal(str(protein))
    goal.carbs_g = Decimal(str(carbs))
    goal.fat_g = Decimal(str(fat))
    goal.fiber_g = Decimal(str(fiber))
    goal.target_weight_kg = data.target_weight_kg
    goal.source = data.source

    # Setting the first goal is the last onboarding step.
    if profile.onboarding_completed_at is None:
        profile.onboarding_completed_at = datetime.now(UTC)
    audit_service.record(
        db,
        "goal.set",
        ctx,
        actor_user_id=user.id,
        metadata={"source": data.source.value, "calories": calories},
    )
    await db.commit()
    await db.refresh(goal)
    return GoalResult(goal=GoalOut.model_validate(goal), warnings=warnings)


async def list_goals(db: AsyncSession, user: User) -> list[GoalOut]:
    return [GoalOut.model_validate(g) for g in await goals.history(db, user.id)]


async def list_sessions(db: AsyncSession, user: User, current_family: UUID) -> list[SessionOut]:
    heads = await sessions.list_active_heads(db, user.id, datetime.now(UTC))
    return [
        SessionOut(
            id=h.family_id,
            user_agent=h.user_agent,
            ip=str(h.ip) if h.ip is not None else None,
            last_active_at=h.created_at,
            current=h.family_id == current_family,
        )
        for h in heads
    ]


async def revoke_session(
    db: AsyncSession, ctx: RequestContext, user: User, family_id: UUID
) -> None:
    if not await sessions.is_family_active(db, family_id, user.id):
        raise not_found("Session not found.")
    await sessions.revoke_family(db, family_id, datetime.now(UTC))
    audit_service.record(
        db, "auth.session_revoked", ctx, actor_user_id=user.id, metadata={"session": str(family_id)}
    )
    await db.commit()
