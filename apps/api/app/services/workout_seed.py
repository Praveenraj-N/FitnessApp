"""Idempotent loader for the exercise library, weekly plan templates and achievements."""

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.achievements import Achievement
from app.models.enums import BodyRegion, Difficulty, Equipment, Mechanic, TrackingType
from app.models.workouts import (
    Exercise,
    MuscleGroup,
    WorkoutPlan,
    WorkoutPlanDay,
    WorkoutPlanExercise,
)
from app.services.food_seed import SEEDS_DIR
from app.services.nutrition_math import search_text_for


@dataclass
class WorkoutSeedResult:
    muscle_groups: int
    exercises: int
    templates: int
    achievements: int


def _load(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)
    return data


async def seed_workouts(db: AsyncSession, seeds_dir: Path = SEEDS_DIR) -> WorkoutSeedResult:
    library = _load(seeds_dir / "exercises.json")

    groups = {g.slug: g for g in (await db.execute(select(MuscleGroup))).scalars()}
    for order, row in enumerate(library["muscle_groups"]):
        group = groups.get(row["slug"]) or MuscleGroup(slug=row["slug"])
        group.name = row["name"]
        group.region = BodyRegion(row["region"])
        group.sort_order = order
        if group.slug not in groups:
            db.add(group)
            groups[group.slug] = group
    await db.flush()

    exercises = {
        e.slug: e
        for e in (await db.execute(select(Exercise).where(Exercise.created_by_user_id.is_(None))))
        .unique()
        .scalars()
    }
    for row in library["exercises"]:
        exercise = exercises.get(row["slug"])
        if exercise is None:
            exercise = Exercise(slug=row["slug"], secondary_muscles=[])
            db.add(exercise)
            exercises[row["slug"]] = exercise
        exercise.name = row["name"]
        exercise.aliases = row["aliases"]
        exercise.search_text = search_text_for(row["name"], row["aliases"])
        exercise.description = row["description"]
        exercise.primary_muscle_group_id = groups[row["primary"]].id
        exercise.secondary_muscles = [groups[s] for s in row["secondary"]]
        exercise.equipment = Equipment(row["equipment"])
        exercise.difficulty = Difficulty(row["difficulty"])
        exercise.mechanic = Mechanic(row["mechanic"])
        exercise.tracking_type = TrackingType(row["tracking"])
        exercise.instructions = row["instructions"]
        exercise.safety_notes = row["safety"]
        exercise.default_increment_kg = Decimal(str(row["increment"]))
    await db.flush()

    templates = _load(seeds_dir / "workout_templates.json")["templates"]
    existing = {
        p.slug: p
        for p in (
            await db.execute(select(WorkoutPlan).where(WorkoutPlan.is_template.is_(True)))
        ).scalars()
    }
    for row in templates:
        plan = existing.get(row["slug"])
        if plan is None:
            plan = WorkoutPlan(slug=row["slug"], is_template=True, days=[])
            db.add(plan)
        plan.name = row["name"]
        plan.description = row["description"]
        # Templates are only ever copied, never logged against, so rebuilding them is safe.
        plan.days.clear()
        await db.flush()
        for day_row in row["days"]:
            day = WorkoutPlanDay(weekday=day_row["weekday"], name=day_row["name"], exercises=[])
            for position, (slug, sets, reps_min, reps_max, rest) in enumerate(day_row["exercises"]):
                day.exercises.append(
                    WorkoutPlanExercise(
                        exercise_id=exercises[slug].id,
                        position=position,
                        target_sets=sets,
                        target_reps_min=reps_min,
                        target_reps_max=reps_max,
                        rest_seconds=rest,
                    )
                )
            plan.days.append(day)

    achievement_count = await _seed_achievements(db, seeds_dir)

    await db.commit()
    return WorkoutSeedResult(len(groups), len(exercises), len(templates), achievement_count)


async def _seed_achievements(db: AsyncSession, seeds_dir: Path) -> int:
    achievements = {a.code: a for a in (await db.execute(select(Achievement))).scalars()}
    rows = _load(seeds_dir / "achievements.json")["achievements"]
    for order, row in enumerate(rows):
        achievement = achievements.get(row["code"]) or Achievement(code=row["code"])
        achievement.name = row["name"]
        achievement.description = row["description"]
        achievement.icon = row["icon"]
        achievement.metric = row["metric"]
        achievement.threshold = row["threshold"]
        achievement.sort_order = order
        if achievement.code not in achievements:
            db.add(achievement)
    return len(rows)
