"""FitCoach tools: read-only views of the signed-in person's own data.

The user always comes from the authenticated session and is never a tool argument, so the model
can't ask for anyone else's data. Arguments are validated and capped; results are compact JSON
kept under a size budget.
"""

import datetime as dt
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.coach.llm import ToolSpec
from app.core.errors import AppError
from app.models.nutrition import FoodLog
from app.models.user import User
from app.repositories import foods, goals, users
from app.repositories import workouts as workout_repo
from app.services import nutrition_service, progress_service, workout_service
from app.services.calculations import age_on
from app.services.user_service import user_today

MAX_RESULT_CHARS = 6000


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class DateArgs(_Args):
    date: dt.date | None = Field(default=None, description="YYYY-MM-DD. Defaults to today.")


class RangeArgs(_Args):
    start_date: date = Field(description="First day, YYYY-MM-DD")
    end_date: date = Field(description="Last day, YYYY-MM-DD (at most 31 days after start)")


class DaysArgs(_Args):
    days: int = Field(default=3, ge=1, le=7, description="How many recent days, 1 to 7")


class HistoryArgs(_Args):
    limit: int = Field(default=5, ge=1, le=10)
    muscle: str | None = Field(
        default=None, description="Muscle group slug, e.g. chest, back, quads, hamstrings"
    )


class ExerciseArgs(_Args):
    exercise: str = Field(min_length=2, max_length=60, description="Exercise name, e.g. leg press")
    sessions: int = Field(default=8, ge=1, le=20)


class RecordsArgs(_Args):
    exercise: str | None = Field(default=None, max_length=60)


class WeightArgs(_Args):
    days: int = Field(default=90, ge=7, le=365)


class SearchArgs(_Args):
    query: str = Field(min_length=2, max_length=60)
    limit: int = Field(default=5, ge=1, le=8)


@dataclass(frozen=True)
class Tool:
    name: str
    label: str  # shown in the chat as "Checked: <label>"
    description: str
    args: type[_Args]
    run: Callable[[AsyncSession, User, Any], Awaitable[Any]]

    def spec(self) -> ToolSpec:
        schema = self.args.model_json_schema()
        schema.pop("title", None)
        return ToolSpec(self.name, self.description, schema)


def _r(value: Any, digits: int = 1) -> float | None:
    return round(float(value), digits) if value is not None else None


async def _today(db: AsyncSession, user: User) -> date:
    return user_today(await users.get_profile(db, user.id))


# --- Executors --------------------------------------------------------------------------------


async def get_user_profile(db: AsyncSession, user: User, _: NoArgs) -> dict[str, Any]:
    profile = await users.get_profile(db, user.id)
    if profile is None:
        return {"profile": None, "note": "The person hasn't completed their profile yet."}
    today = user_today(profile)
    return {
        "age": age_on(profile.date_of_birth, today),
        "sex_for_calculation": profile.sex_for_calculation.value,
        "height_cm": _r(profile.height_cm),
        "weight_kg": _r(profile.weight_kg),
        "activity_level": profile.activity_level.value,
        "goal": profile.fitness_goal.value,
        "diet_preference": profile.diet_preference.value,
        "allergies": profile.allergies,
        "units": profile.unit_system.value,
        "workout_days_per_week": profile.workout_days_per_week,
    }


async def get_targets(db: AsyncSession, user: User, args: DateArgs) -> dict[str, Any]:
    day = args.date or await _today(db, user)
    goal = await goals.current(db, user.id, day)
    if goal is None:
        return {"targets": None, "note": "No daily targets set yet."}
    return {
        "date": day.isoformat(),
        "goal": goal.goal_type.value,
        "calories": goal.target_calories,
        "protein_g": _r(goal.protein_g),
        "carbs_g": _r(goal.carbs_g),
        "fat_g": _r(goal.fat_g),
        "fiber_g": _r(goal.fiber_g),
        "target_weight_kg": _r(goal.target_weight_kg),
        "source": goal.source.value,
    }


async def get_nutrition_summary(db: AsyncSession, user: User, args: RangeArgs) -> dict[str, Any]:
    start, end = sorted((args.start_date, args.end_date))
    start = max(start, end - timedelta(days=30))
    data = await nutrition_service.analytics(db, user, start, end)
    if data.days_logged == 0:
        return {"days_logged": 0, "note": "No food logged in this period."}
    return {
        "start": data.start.isoformat(),
        "end": data.end.isoformat(),
        "days_logged": data.days_logged,
        "average_on_logged_days": {k: _r(v) for k, v in data.average.model_dump().items()},
        "protein_target_days": data.protein_target_days,
        "calorie_target_days_within_10pct": data.calorie_target_days,
        "macro_split_pct": data.macro_split,
        "days": [
            {
                "date": d.date.isoformat(),
                "calories": _r(d.calories, 0),
                "protein_g": _r(d.protein_g),
                "target_calories": _r(d.target_calories, 0),
                "target_protein_g": _r(d.target_protein_g),
            }
            for d in data.days
            if d.calories > 0
        ],
    }


async def get_recent_meals(db: AsyncSession, user: User, args: DaysArgs) -> dict[str, Any]:
    today = await _today(db, user)
    rows = (
        await db.execute(
            select(FoodLog)
            .where(FoodLog.user_id == user.id, FoodLog.log_date > today - timedelta(days=args.days))
            .order_by(FoodLog.log_date.desc(), FoodLog.meal_type, FoodLog.logged_at)
        )
    ).scalars()
    days: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for log in rows:
        days.setdefault(log.log_date.isoformat(), {}).setdefault(log.meal_type.value, []).append(
            {
                "food": log.food_name,
                "portion": log.serving_label
                or (f"{_r(log.amount_g, 0)} g" if log.amount_g else None),
                "calories": _r(log.calories, 0),
                "protein_g": _r(log.protein_g),
            }
        )
    return {"days": days} if days else {"days": {}, "note": "Nothing logged in this period."}


async def get_workout_schedule(db: AsyncSession, user: User, _: NoArgs) -> dict[str, Any]:
    today = await workout_service.today(db, user)
    plan = today.plan
    return {
        "date": today.date.isoformat(),
        "active_plan": plan.name if plan else None,
        "plan_days": [
            {
                "weekday": d.weekday,
                "name": d.name,
                "rest_day": d.is_rest_day,
                "exercises": [e.exercise.name for e in d.exercises],
            }
            for d in (plan.days if plan else [])
        ],
        "today": (
            {
                "name": today.day.name,
                "rest_day": today.day.is_rest_day,
                "exercises": [
                    {
                        "name": e.exercise.name,
                        "suggestion": e.suggestion.message if e.suggestion else None,
                    }
                    for e in today.exercises
                ],
            }
            if today.day
            else None
        ),
        "week": today.week.model_dump(),
        "in_progress_workout": today.active_session.name if today.active_session else None,
        "note": None if plan else "No active workout plan.",
    }


async def get_workout_history(db: AsyncSession, user: User, args: HistoryArgs) -> dict[str, Any]:
    page = await workout_service.history(
        db, user, exercise_id=None, muscle=args.muscle, limit=args.limit, offset=0
    )
    return {
        "total_completed": page.total,
        "workouts": [
            {
                "date": s.session_date.isoformat(),
                "name": s.name,
                "exercises": s.exercise_names,
                "sets": s.sets_count,
                "volume_kg": _r(s.total_volume_kg, 0),
                "minutes": round(s.duration_seconds / 60) if s.duration_seconds else None,
                "records_set": s.records_count,
            }
            for s in page.items
        ],
    }


async def _find_exercise(db: AsyncSession, user: User, name: str) -> Any:
    items, _ = await workout_repo.search_exercises(
        db, user.id, name, muscle=None, equipment=None, difficulty=None, limit=1, offset=0
    )
    return items[0] if items else None


async def get_exercise_history(db: AsyncSession, user: User, args: ExerciseArgs) -> dict[str, Any]:
    exercise = await _find_exercise(db, user, args.exercise)
    if exercise is None:
        return {"exercise": None, "note": f"No exercise called '{args.exercise}' in the library."}
    history = await workout_service.exercise_history(db, user, exercise.slug)
    sessions = history.sessions[: args.sessions]
    return {
        "exercise": exercise.name,
        "sessions_logged": len(history.sessions),
        "sessions": [
            {
                "date": s.session_date.isoformat(),
                "sets": [
                    f"{_r(x.weight_kg)} kg x {x.reps}"
                    if x.weight_kg is not None
                    else f"{x.reps} reps"
                    for x in s.sets
                    if x.set_type.value == "working"
                ],
                "volume_kg": _r(s.volume_kg, 0),
                "best_weight_kg": _r(s.best_weight_kg),
                "estimated_1rm_kg": _r(s.est_1rm),
            }
            for s in sessions
        ],
        "records": [
            {
                "type": r.record_type.value,
                "value": _r(r.value),
                "date": r.achieved_at.date().isoformat(),
            }
            for r in history.records
        ],
        "note": None if sessions else f"No {exercise.name} sessions logged yet.",
    }


async def get_personal_records(db: AsyncSession, user: User, args: RecordsArgs) -> dict[str, Any]:
    data = await workout_service.records(db, user)
    wanted = args.exercise.lower() if args.exercise else None
    exercises = [
        {
            "exercise": e.exercise.name,
            "records": [
                {
                    "type": r.record_type.value,
                    "value": _r(r.value),
                    "date": r.achieved_at.date().isoformat(),
                }
                for r in e.records
            ],
        }
        for e in data.exercises
        if wanted is None or wanted in e.exercise.name.lower()
    ]
    return {"exercises": exercises} if exercises else {"exercises": [], "note": "No records yet."}


async def get_weight_history(db: AsyncSession, user: User, args: WeightArgs) -> dict[str, Any]:
    series = await progress_service.weight_series(db, user, args.days)
    points = series.points
    step = max(1, len(points) // 40)  # keep the result small; the trend carries the story
    return {
        "days": args.days,
        "weigh_ins": len(points),
        "latest_kg": series.latest_kg,
        "latest_on": series.latest_on.isoformat() if series.latest_on else None,
        "trend_kg": series.trend_kg,
        "change_over_range_kg": series.change_kg,
        "weekly_rate_kg": series.weekly_rate_kg,
        "goal": series.goal_type.value if series.goal_type else None,
        "target_weight_kg": series.target_weight_kg,
        "points": [
            {"date": p.date.isoformat(), "weight_kg": p.weight_kg, "trend_kg": p.trend_kg}
            for p in points[::step]
        ],
        "note": None if points else "No weigh-ins in this period.",
    }


async def get_progress_summary(db: AsyncSession, user: User, _: NoArgs) -> dict[str, Any]:
    summary = await progress_service.summary(db, user)
    training = await workout_service.analytics(db, user, 8)
    return {
        "weight": {
            "trend_kg": summary.weight.trend_kg,
            "change_90d_kg": summary.weight.change_kg,
            "weekly_rate_kg": summary.weight.weekly_rate_kg,
        },
        "measurements": [m.model_dump(mode="json") for m in summary.measurements],
        "progress_photos": summary.photos_count,
        "training_last_8_weeks": {
            "workouts_per_week": [w.workouts for w in training.weeks],
            "weekly_target": training.weekly_target,
            "weeks_on_target": training.weeks_on_target,
            "sets_by_muscle": {m.name: m.sets for m in training.muscle_groups},
            "top_lifts_estimated_1rm_kg": {
                lift.exercise.name: [p.est_1rm for p in lift.points] for lift in training.top_lifts
            },
        },
    }


async def search_foods(db: AsyncSession, user: User, args: SearchArgs) -> dict[str, Any]:
    items, _ = await foods.search(db, user.id, args.query, limit=args.limit)
    return {
        "foods": [
            {
                "name": f.name,
                "per_100g": {
                    "calories": _r(f.calories_per_100, 0),
                    "protein_g": _r(f.protein_per_100),
                    "carbs_g": _r(f.carbs_per_100),
                    "fat_g": _r(f.fat_per_100),
                },
                "diet_type": f.diet_type.value,
                "servings": [f"{s.label} = {_r(s.grams, 0)} g" for s in f.servings[:3]],
            }
            for f in items
        ],
        "source": "FitTrack food database (estimates)",
    }


async def search_exercises(db: AsyncSession, user: User, args: SearchArgs) -> dict[str, Any]:
    items, _ = await workout_repo.search_exercises(
        db,
        user.id,
        args.query,
        muscle=None,
        equipment=None,
        difficulty=None,
        limit=args.limit,
        offset=0,
    )
    return {
        "exercises": [
            {
                "name": e.name,
                "primary_muscle": e.primary_muscle.name,
                "equipment": e.equipment.value,
                "difficulty": e.difficulty.value,
            }
            for e in items
        ]
    }


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in [
        Tool(
            "get_user_profile",
            "your profile",
            (
                "The person's profile: age, sex used for calculations, height, weight, goal, diet "
                "preference, allergies, activity level and units."
            ),
            NoArgs,
            get_user_profile,
        ),
        Tool(
            "get_targets",
            "your daily targets",
            ("Calorie and macro targets in effect on a date (default today), plus target weight."),
            DateArgs,
            get_targets,
        ),
        Tool(
            "get_nutrition_summary",
            "your food log",
            (
                "Daily calorie and protein totals against targets for a date range (max 31 days), "
                "with averages over logged days and macro split."
            ),
            RangeArgs,
            get_nutrition_summary,
        ),
        Tool(
            "get_recent_meals",
            "your recent meals",
            ("Foods logged in the last few days (max 7), grouped by day and meal."),
            DaysArgs,
            get_recent_meals,
        ),
        Tool(
            "get_workout_schedule",
            "your workout plan",
            (
                "The active weekly workout plan, today's planned workout with suggested "
                "progressions, and this week's workout count and streak."
            ),
            NoArgs,
            get_workout_schedule,
        ),
        Tool(
            "get_workout_history",
            "your workout history",
            (
                "Recent completed workouts, optionally for one muscle group: date, exercises, "
                "sets and volume."
            ),
            HistoryArgs,
            get_workout_history,
        ),
        Tool(
            "get_exercise_history",
            "your exercise history",
            (
                "Sessions for one exercise (found by name): working sets, volume, best weight and "
                "estimated 1RM per session, plus current records."
            ),
            ExerciseArgs,
            get_exercise_history,
        ),
        Tool(
            "get_personal_records",
            "your records",
            ("Current personal records, optionally filtered by exercise name."),
            RecordsArgs,
            get_personal_records,
        ),
        Tool(
            "get_weight_history",
            "your weight trend",
            (
                "Weigh-ins with the 7-day trend, change over the range, weekly rate, goal and "
                "target weight."
            ),
            WeightArgs,
            get_weight_history,
        ),
        Tool(
            "get_progress_summary",
            "your progress",
            (
                "Weight trend, body measurement changes, and training over the last 8 weeks "
                "(frequency, sets per muscle, strength on top lifts)."
            ),
            NoArgs,
            get_progress_summary,
        ),
        Tool(
            "search_foods",
            "the food database",
            (
                "Search the food database (Indian foods first) for nutrition per 100 g and common "
                "serving sizes. Use this for any food's calories or protein."
            ),
            SearchArgs,
            search_foods,
        ),
        Tool(
            "search_exercises",
            "the exercise library",
            ("Search the exercise library by name or alias."),
            SearchArgs,
            search_exercises,
        ),
    ]
}


def tool_specs() -> list[ToolSpec]:
    return [t.spec() for t in TOOLS.values()]


def _shrink(data: Any) -> str:
    """Serialises within the size budget by halving the longest lists until it fits."""
    text = json.dumps(data, default=str, separators=(",", ":"))
    while len(text) > MAX_RESULT_CHARS and isinstance(data, dict):
        lists = [(k, v) for k, v in data.items() if isinstance(v, list) and len(v) > 1]
        if not lists:
            break
        key, longest = max(lists, key=lambda kv: len(kv[1]))
        data = {**data, key: longest[: len(longest) // 2], "truncated": True}
        text = json.dumps(data, default=str, separators=(",", ":"))
    return text[:MAX_RESULT_CHARS]


async def execute(db: AsyncSession, user: User, name: str, raw_input: Any) -> tuple[str, bool]:
    """Runs a tool for the signed-in user. Returns (result JSON, is_error)."""
    tool = TOOLS.get(name)
    if tool is None:
        return json.dumps({"error": f"Unknown tool {name}"}), True
    try:
        args = tool.args.model_validate(raw_input if isinstance(raw_input, dict) else {})
    except ValidationError as exc:
        issues = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
        return json.dumps({"error": "Invalid arguments", "issues": issues}), True
    try:
        return _shrink(await tool.run(db, user, args)), False
    except AppError as exc:
        return json.dumps({"error": exc.message}), True
