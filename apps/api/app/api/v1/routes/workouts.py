from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.deps import AnalyticsUser, CurrentUser, DbSession
from app.models.enums import Difficulty, Equipment
from app.schemas.common import Envelope, Message, ok
from app.schemas.workouts import (
    AchievementOut,
    CompletionOut,
    CustomExerciseCreate,
    ExerciseHistory,
    ExerciseOut,
    ExercisePage,
    HistoryPage,
    MuscleGroupOut,
    PlanCreate,
    PlanDayIn,
    PlanOut,
    PlanUpdate,
    RecordsOut,
    SessionStart,
    SessionUpdate,
    SetResult,
    SetUpsert,
    TodayOut,
    WorkoutAnalytics,
    WorkoutSessionOut,
)
from app.services import achievement_service
from app.services import workout_service as svc

router = APIRouter(prefix="/workouts", tags=["workouts"])


# --- Exercise library -------------------------------------------------------------------------


@router.get("/exercises", response_model=Envelope[ExercisePage])
async def search_exercises(
    user: CurrentUser,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    muscle: Annotated[str | None, Query(max_length=40, description="Muscle group slug")] = None,
    equipment: Equipment | None = None,
    difficulty: Difficulty | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 60,
    offset: Annotated[int, Query(ge=0, le=1000)] = 0,
) -> Envelope[ExercisePage]:
    return ok(
        await svc.search_exercises(
            db,
            user,
            q,
            muscle=muscle,
            equipment=equipment,
            difficulty=difficulty,
            limit=limit,
            offset=offset,
        )
    )


@router.post(
    "/exercises", status_code=status.HTTP_201_CREATED, response_model=Envelope[ExerciseOut]
)
async def create_exercise(
    data: CustomExerciseCreate, user: CurrentUser, db: DbSession
) -> Envelope[ExerciseOut]:
    return ok(await svc.create_custom_exercise(db, user, data))


@router.get("/muscle-groups", response_model=Envelope[list[MuscleGroupOut]])
async def muscle_groups(_user: CurrentUser, db: DbSession) -> Envelope[list[MuscleGroupOut]]:
    return ok(await svc.muscle_groups(db))


@router.get("/exercises/{slug}", response_model=Envelope[ExerciseOut])
async def get_exercise(slug: str, user: CurrentUser, db: DbSession) -> Envelope[ExerciseOut]:
    return ok(await svc.get_exercise(db, user, slug))


@router.get("/exercises/{slug}/history", response_model=Envelope[ExerciseHistory])
async def exercise_history(
    slug: str, user: CurrentUser, db: DbSession
) -> Envelope[ExerciseHistory]:
    """Your sessions for this exercise (newest first) with estimated 1RM, and current records."""
    return ok(await svc.exercise_history(db, user, slug))


# --- Plans ------------------------------------------------------------------------------------


@router.get("/templates", response_model=Envelope[list[PlanOut]])
async def templates(_user: CurrentUser, db: DbSession) -> Envelope[list[PlanOut]]:
    return ok(await svc.list_templates(db))


@router.get("/plans", response_model=Envelope[list[PlanOut]])
async def list_plans(user: CurrentUser, db: DbSession) -> Envelope[list[PlanOut]]:
    return ok(await svc.list_plans(db, user))


@router.post("/plans", status_code=status.HTTP_201_CREATED, response_model=Envelope[PlanOut])
async def create_plan(data: PlanCreate, user: CurrentUser, db: DbSession) -> Envelope[PlanOut]:
    """An empty weekly plan, or a copy of a template (or of one of your plans) to customise."""
    return ok(await svc.create_plan(db, user, data))


@router.get("/plans/{plan_id}", response_model=Envelope[PlanOut])
async def get_plan(plan_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[PlanOut]:
    return ok(await svc.get_plan(db, user, plan_id))


@router.patch("/plans/{plan_id}", response_model=Envelope[PlanOut])
async def update_plan(
    plan_id: UUID, data: PlanUpdate, user: CurrentUser, db: DbSession
) -> Envelope[PlanOut]:
    return ok(await svc.update_plan(db, user, plan_id, data))


@router.delete("/plans/{plan_id}", response_model=Envelope[Message])
async def delete_plan(plan_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[Message]:
    await svc.delete_plan(db, user, plan_id)
    return ok(Message(message="Plan deleted."))


@router.post("/plans/{plan_id}/activate", response_model=Envelope[PlanOut])
async def activate_plan(plan_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[PlanOut]:
    return ok(await svc.activate_plan(db, user, plan_id))


@router.put("/plans/{plan_id}/days/{weekday}", response_model=Envelope[PlanOut])
async def put_day(
    plan_id: UUID, weekday: int, data: PlanDayIn, user: CurrentUser, db: DbSession
) -> Envelope[PlanOut]:
    """Replaces one weekday (0 = Monday): its name, rest-day flag and exercise list."""
    return ok(await svc.put_day(db, user, plan_id, weekday, data))


# --- Today, sessions and sets -----------------------------------------------------------------


@router.get("/today", response_model=Envelope[TodayOut])
async def today(user: CurrentUser, db: DbSession) -> Envelope[TodayOut]:
    """Today's planned day with suggestions, any workout in progress, and this week's stats."""
    return ok(await svc.today(db, user))


@router.post(
    "/sessions", status_code=status.HTTP_201_CREATED, response_model=Envelope[WorkoutSessionOut]
)
async def start_session(
    data: SessionStart, response: Response, user: CurrentUser, db: DbSession
) -> Envelope[WorkoutSessionOut]:
    session, created = await svc.start_session(db, user, data)
    if not created:
        response.status_code = status.HTTP_200_OK
    return ok(session)


@router.get("/sessions/active", response_model=Envelope[WorkoutSessionOut | None])
async def active_session(user: CurrentUser, db: DbSession) -> Envelope[WorkoutSessionOut | None]:
    return ok(await svc.active_session(db, user))


@router.get("/sessions/{session_id}", response_model=Envelope[WorkoutSessionOut])
async def get_session(
    session_id: UUID, user: CurrentUser, db: DbSession
) -> Envelope[WorkoutSessionOut]:
    return ok(await svc.get_session(db, user, session_id))


@router.patch("/sessions/{session_id}", response_model=Envelope[WorkoutSessionOut])
async def update_session(
    session_id: UUID, data: SessionUpdate, user: CurrentUser, db: DbSession
) -> Envelope[WorkoutSessionOut]:
    return ok(await svc.update_session(db, user, session_id, data))


@router.delete("/sessions/{session_id}", response_model=Envelope[Message])
async def delete_session(session_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[Message]:
    await svc.delete_session(db, user, session_id)
    return ok(Message(message="Workout deleted."))


@router.put("/sessions/{session_id}/sets/{set_id}", response_model=Envelope[SetResult])
async def upsert_set(
    session_id: UUID, set_id: UUID, data: SetUpsert, user: CurrentUser, db: DbSession
) -> Envelope[SetResult]:
    """Create or update a set. `set_id` comes from the client so retries are safe."""
    return ok(await svc.upsert_set(db, user, session_id, set_id, data))


@router.delete("/sessions/{session_id}/sets/{set_id}", response_model=Envelope[Message])
async def delete_set(
    session_id: UUID, set_id: UUID, user: CurrentUser, db: DbSession
) -> Envelope[Message]:
    await svc.delete_set(db, user, session_id, set_id)
    return ok(Message(message="Set removed."))


@router.post("/sessions/{session_id}/complete", response_model=Envelope[CompletionOut])
async def complete_session(
    session_id: UUID, user: CurrentUser, db: DbSession
) -> Envelope[CompletionOut]:
    """Finishes the workout: totals volume, records new personal bests, unlocks achievements."""
    return ok(await svc.complete_session(db, user, session_id))


# --- History and records ----------------------------------------------------------------------


@router.get("/history", response_model=Envelope[HistoryPage])
async def history(
    user: CurrentUser,
    db: DbSession,
    exercise_id: UUID | None = None,
    muscle: Annotated[str | None, Query(max_length=40)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Envelope[HistoryPage]:
    return ok(
        await svc.history(
            db, user, exercise_id=exercise_id, muscle=muscle, limit=limit, offset=offset
        )
    )


@router.get("/records", response_model=Envelope[RecordsOut])
async def records(user: CurrentUser, db: DbSession) -> Envelope[RecordsOut]:
    return ok(await svc.records(db, user))


@router.get("/analytics", response_model=Envelope[WorkoutAnalytics])
async def analytics(
    user: AnalyticsUser, db: DbSession, weeks: Annotated[int, Query(ge=4, le=52)] = 12
) -> Envelope[WorkoutAnalytics]:
    """Premium. Weekly workouts, sets and volume; sets per muscle group; estimated 1RM trends."""
    return ok(await svc.analytics(db, user, weeks))


achievements_router = APIRouter(prefix="/achievements", tags=["achievements"])


@achievements_router.get("", response_model=Envelope[list[AchievementOut]])
async def achievements(user: CurrentUser, db: DbSession) -> Envelope[list[AchievementOut]]:
    return ok(await achievement_service.list_achievements(db, user))
