"""Deterministic insight rules. Each rule looks at a snapshot of the person's recent data and
either returns one insight, with the numbers behind it, or nothing. No model is involved."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel

from app.models.enums import DietPreference, FitnessGoal

Kind = Literal["positive", "suggestion", "attention"]


class Insight(BaseModel):
    id: str
    kind: Kind
    title: str
    body: str
    link: str | None = None
    data: dict[str, float | int | str | None] = {}


@dataclass(frozen=True)
class DayFood:
    day: date
    calories: float
    protein_g: float
    target_calories: float | None
    target_protein_g: float | None


@dataclass(frozen=True)
class Lift:
    name: str
    points: list[tuple[date, float]]  # (session date, estimated 1RM), oldest first


@dataclass
class Snapshot:
    today: date
    goal: FitnessGoal | None = None
    diet: DietPreference | None = None
    food_days: list[DayFood] = field(default_factory=list)  # last 7 complete days, logged only
    ever_logged_food: bool = False
    last_workout: date | None = None
    workouts_this_week: int = 0
    weekly_target: int = 3
    has_plan: bool = False
    lifts: list[Lift] = field(default_factory=list)
    weekly_rate_kg: float | None = None
    records_last_7_days: int = 0


PROTEIN_IDEAS = {
    DietPreference.VEGETARIAN: "paneer, curd, dal, chana or sprouts",
    DietPreference.VEGAN: "tofu, soya chunks, dal, chana or peanuts",
    DietPreference.EGGETARIAN: "eggs, paneer, curd or dal",
    DietPreference.NON_VEGETARIAN: "eggs, chicken, fish, paneer or dal",
}


def protein_below_target(s: Snapshot) -> Insight | None:
    days = [d for d in s.food_days if d.target_protein_g]
    if len(days) < 3:
        return None
    short = [d for d in days if d.protein_g < 0.9 * (d.target_protein_g or 0)]
    if len(short) < max(3, len(days) // 2 + 1):
        return None
    avg = sum(d.protein_g for d in days) / len(days)
    target = sum(d.target_protein_g or 0 for d in days) / len(days)
    ideas = PROTEIN_IDEAS.get(
        s.diet or DietPreference.VEGETARIAN, PROTEIN_IDEAS[DietPreference.VEGETARIAN]
    )
    return Insight(
        id="protein_below_target",
        kind="suggestion",
        title=f"Protein was under target on {len(short)} of {len(days)} logged days",
        body=(
            f"You averaged {avg:.0f} g a day against a {target:.0f} g target. "
            f"Adding a portion of {ideas} to one more meal usually closes the gap."
        ),
        link="/nutrition/analytics",
        data={
            "days_short": len(short),
            "days": len(days),
            "avg_g": round(avg),
            "target_g": round(target),
        },
    )


def protein_on_track(s: Snapshot) -> Insight | None:
    days = [d for d in s.food_days if d.target_protein_g]
    hit = [d for d in days if d.protein_g >= 0.9 * (d.target_protein_g or 0)]
    if len(days) < 4 or len(hit) < len(days) - 1:
        return None
    return Insight(
        id="protein_on_track",
        kind="positive",
        title=f"Protein on target {len(hit)} of {len(days)} days",
        body="That consistency is what builds and keeps muscle. Keep it going.",
        link="/nutrition/analytics",
        data={"days_hit": len(hit), "days": len(days)},
    )


def calories_well_below(s: Snapshot) -> Insight | None:
    days = [d for d in s.food_days if d.target_calories]
    if len(days) < 3:
        return None
    avg = sum(d.calories for d in days) / len(days)
    target = sum(d.target_calories or 0 for d in days) / len(days)
    if avg >= 0.75 * target:
        return None
    return Insight(
        id="calories_well_below",
        kind="attention",
        title="You've been eating well under your target",
        body=(
            f"Logged days averaged {avg:.0f} kcal against {target:.0f} kcal. If that's accurate, "
            "eating this little can cost muscle and energy. If some meals didn't get logged, "
            "your totals will look lower than they were."
        ),
        link="/nutrition/analytics",
        data={"avg_kcal": round(avg), "target_kcal": round(target)},
    )


def logging_gap(s: Snapshot) -> Insight | None:
    if not s.ever_logged_food or len(s.food_days) > 2:
        return None
    return Insight(
        id="logging_gap",
        kind="suggestion",
        title=f"Food logged on {len(s.food_days)} of the last 7 days",
        body="Trends need a few days of data. Logging just breakfast and lunch still helps.",
        link="/nutrition",
        data={"days_logged": len(s.food_days)},
    )


def workout_gap(s: Snapshot) -> Insight | None:
    if not s.has_plan or s.last_workout is None:
        return None
    gap = (s.today - s.last_workout).days
    if gap < 5:
        return None
    return Insight(
        id="workout_gap",
        kind="suggestion",
        title=f"No workout in {gap} days",
        body=(
            f"Your plan has {s.weekly_target} sessions a week. A short session today is enough "
            "to get back into the rhythm."
        ),
        link="/workouts/today",
        data={"days": gap, "weekly_target": s.weekly_target},
    )


def weekly_target_met(s: Snapshot) -> Insight | None:
    if s.workouts_this_week < s.weekly_target or s.weekly_target == 0:
        return None
    return Insight(
        id="weekly_target_met",
        kind="positive",
        title=f"Weekly target reached: {s.workouts_this_week} workouts",
        body="You've done every session you planned this week.",
        link="/workouts/history",
        data={"workouts": s.workouts_this_week, "target": s.weekly_target},
    )


def strength_up(s: Snapshot) -> Insight | None:
    best: tuple[float, Lift] | None = None
    for lift in s.lifts:
        recent = [(d, v) for d, v in lift.points if d >= s.today - timedelta(weeks=6)]
        if len(recent) < 2 or recent[0][1] <= 0:
            continue
        change = (recent[-1][1] - recent[0][1]) / recent[0][1]
        if change >= 0.05 and (best is None or change > best[0]):
            best = (change, lift)
    if best is None:
        return None
    change, lift = best
    return Insight(
        id="strength_up",
        kind="positive",
        title=f"{lift.name}: estimated 1RM up {change * 100:.0f}% in 6 weeks",
        body="Your strength is moving the right way. Keep adding weight or reps gradually.",
        link="/workouts/records",
        data={"exercise": lift.name, "change_pct": round(change * 100)},
    )


def weight_against_goal(s: Snapshot) -> Insight | None:
    rate = s.weekly_rate_kg
    if rate is None or s.goal is None:
        return None
    if s.goal is FitnessGoal.WEIGHT_LOSS and rate > 0.1:
        body = (
            "Your trend is going up while your goal is weight loss. "
            "Check portions of rice, roti and oil first."
        )
    elif s.goal is FitnessGoal.MUSCLE_GAIN and rate < -0.1:
        body = (
            "Your trend is going down while your goal is muscle gain. "
            "A little more food on training days helps."
        )
    else:
        return None
    return Insight(
        id="weight_against_goal",
        kind="attention",
        title=f"Weight trend: {rate:+.1f} kg a week",
        body=body,
        link="/progress/weight",
        data={"weekly_rate_kg": rate, "goal": s.goal.value},
    )


def new_records(s: Snapshot) -> Insight | None:
    if s.records_last_7_days == 0:
        return None
    n = s.records_last_7_days
    return Insight(
        id="new_records",
        kind="positive",
        title=f"{n} new personal record{'s' if n > 1 else ''} this week",
        body="Beating an earlier best is the clearest sign your training is working.",
        link="/workouts/records",
        data={"records": n},
    )


# Attention first, then suggestions, then wins; at most MAX_INSIGHTS are shown.
RULES: list[Callable[[Snapshot], Insight | None]] = [
    calories_well_below,
    weight_against_goal,
    protein_below_target,
    workout_gap,
    logging_gap,
    strength_up,
    new_records,
    weekly_target_met,
    protein_on_track,
]
MAX_INSIGHTS = 4


def evaluate(snapshot: Snapshot) -> list[Insight]:
    found = [i for rule in RULES if (i := rule(snapshot)) is not None]
    return found[:MAX_INSIGHTS]
