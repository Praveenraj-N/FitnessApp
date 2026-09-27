"""Personal data export: a ZIP of CSV files the user can open in any spreadsheet."""

import csv
import io
import json
import zipfile
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.goal import Goal
from app.models.nutrition import FoodLog
from app.models.progress import BodyMeasurement, ProgressPhoto
from app.models.user import User
from app.models.workouts import Exercise, ExerciseSet, PersonalRecord, WorkoutSession
from app.repositories import users

README = """FitTrack AI data export
Generated: {generated} (UTC)

Files
- profile.json            Your account and fitness profile
- goals.csv               Calorie and macro targets, with the date each took effect
- food_log.csv            Every food diary entry (nutrition values as logged)
- workouts.csv            Every logged set, one row per set
- body_measurements.csv   Weight and body measurements
- personal_records.csv    Records you set, with the previous best
- progress_photos.csv     Photo details. Download the photos themselves from the app.

Units: kg, cm, g, mg (sodium), kcal. Dates are in your timezone, timestamps in UTC.
Nutrition and strength values are estimates.
"""


def _csv(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    for row in rows:
        writer.writerow(["" if v is None else v for v in row])
    return out.getvalue()


async def build_export(db: AsyncSession, user: User) -> bytes:
    profile = await users.get_profile(db, user.id)

    async def all_rows(model: Any, *order: Any) -> list[Any]:
        result = await db.execute(select(model).where(model.user_id == user.id).order_by(*order))
        return list(result.unique().scalars())

    goals = await all_rows(Goal, Goal.effective_from)
    food = await all_rows(FoodLog, FoodLog.log_date, FoodLog.logged_at)
    measurements = await all_rows(BodyMeasurement, BodyMeasurement.measured_on)
    photos = await all_rows(ProgressPhoto, ProgressPhoto.taken_on)
    records = await all_rows(PersonalRecord, PersonalRecord.achieved_at)
    sessions = {s.id: s for s in await all_rows(WorkoutSession, WorkoutSession.session_date)}
    sets = await all_rows(ExerciseSet, ExerciseSet.completed_at)
    names = {
        e.id: e.name
        for e in (
            await db.execute(select(Exercise).where(Exercise.id.in_({s.exercise_id for s in sets})))
        )
        .unique()
        .scalars()
    }

    profile_json: dict[str, Any] = {
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "created_at": user.created_at.isoformat(),
        "profile": None,
    }
    if profile is not None:
        profile_json["profile"] = {
            "date_of_birth": profile.date_of_birth.isoformat(),
            "sex_for_calculation": profile.sex_for_calculation.value,
            "height_cm": float(profile.height_cm),
            "weight_kg": float(profile.weight_kg),
            "activity_level": profile.activity_level.value,
            "fitness_goal": profile.fitness_goal.value,
            "diet_preference": profile.diet_preference.value,
            "allergies": profile.allergies,
            "unit_system": profile.unit_system.value,
            "workout_days_per_week": profile.workout_days_per_week,
            "timezone": profile.timezone,
        }

    files = {
        "README.txt": README.format(generated=datetime.now(UTC).strftime("%Y-%m-%d %H:%M")),
        "profile.json": json.dumps(profile_json, indent=2),
        "goals.csv": _csv(
            [
                "effective_from",
                "goal",
                "calories",
                "protein_g",
                "carbs_g",
                "fat_g",
                "fiber_g",
                "source",
            ],
            (
                [
                    g.effective_from,
                    g.goal_type.value,
                    g.target_calories,
                    g.protein_g,
                    g.carbs_g,
                    g.fat_g,
                    g.fiber_g,
                    g.source.value,
                ]
                for g in goals
            ),
        ),
        "food_log.csv": _csv(
            [
                "date",
                "meal",
                "food",
                "portion",
                "quantity",
                "grams",
                "calories",
                "protein_g",
                "carbs_g",
                "fat_g",
                "fiber_g",
                "sugar_g",
                "sodium_mg",
                "source",
            ],
            (
                [
                    f.log_date,
                    f.meal_type.value,
                    f.food_name,
                    f.serving_label,
                    f.quantity,
                    f.amount_g,
                    f.calories,
                    f.protein_g,
                    f.carbs_g,
                    f.fat_g,
                    f.fiber_g,
                    f.sugar_g,
                    f.sodium_mg,
                    f.source.value,
                ]
                for f in food
            ),
        ),
        "workouts.csv": _csv(
            [
                "date",
                "workout",
                "status",
                "exercise",
                "set",
                "set_type",
                "weight_kg",
                "reps",
                "duration_seconds",
                "distance_m",
                "rpe",
            ],
            (
                [
                    sessions[s.session_id].session_date,
                    sessions[s.session_id].name,
                    sessions[s.session_id].status.value,
                    names.get(s.exercise_id, "Exercise"),
                    s.set_number,
                    s.set_type.value,
                    s.weight_kg,
                    s.reps,
                    s.duration_seconds,
                    s.distance_m,
                    s.rpe,
                ]
                for s in sorted(
                    sets,
                    key=lambda x: (
                        sessions[x.session_id].session_date,
                        x.exercise_order,
                        x.set_number,
                    ),
                )
                if s.session_id in sessions
            ),
        ),
        "body_measurements.csv": _csv(
            [
                "date",
                "weight_kg",
                "body_fat_pct",
                "waist_cm",
                "chest_cm",
                "hip_cm",
                "arm_cm",
                "thigh_cm",
                "neck_cm",
                "notes",
            ],
            (
                [
                    m.measured_on,
                    m.weight_kg,
                    m.body_fat_pct,
                    m.waist_cm,
                    m.chest_cm,
                    m.hip_cm,
                    m.arm_cm,
                    m.thigh_cm,
                    m.neck_cm,
                    m.notes,
                ]
                for m in measurements
            ),
        ),
        "personal_records.csv": _csv(
            ["achieved_at", "exercise", "record", "value", "previous_value", "weight_kg", "reps"],
            (
                [
                    r.achieved_at.isoformat(),
                    r.exercise.name,
                    r.record_type.value,
                    r.value,
                    r.previous_value,
                    r.weight_kg,
                    r.reps,
                ]
                for r in records
            ),
        ),
        "progress_photos.csv": _csv(
            ["taken_on", "pose", "width", "height", "size_bytes", "uploaded_at"],
            (
                [
                    p.taken_on,
                    p.pose.value,
                    p.width,
                    p.height,
                    p.size_bytes,
                    p.created_at.isoformat(),
                ]
                for p in photos
            ),
        ),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()
