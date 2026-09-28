from datetime import date, timedelta

from app.ai.insights.rules import DayFood, Lift, Snapshot, evaluate
from app.models.enums import DietPreference, FitnessGoal

TODAY = date(2026, 9, 28)


def days(protein: list[float], *, target: float = 120, calories: float = 2000) -> list[DayFood]:
    return [
        DayFood(TODAY - timedelta(days=i + 1), calories, p, 2100, target)
        for i, p in enumerate(protein)
    ]


def ids(s: Snapshot) -> list[str]:
    return [i.id for i in evaluate(s)]


def test_protein_below_target_uses_indian_diet_aware_ideas() -> None:
    s = Snapshot(
        today=TODAY, diet=DietPreference.VEGETARIAN, food_days=days([80, 90, 70, 100, 125])
    )
    insight = evaluate(s)[0]
    assert insight.id == "protein_below_target"
    assert insight.title == "Protein was under target on 4 of 5 logged days"
    assert "paneer" in insight.body and "chicken" not in insight.body
    assert insight.data["avg_g"] == 93


def test_protein_rules_need_enough_data() -> None:
    assert ids(Snapshot(today=TODAY, food_days=days([50, 60]))) == []
    assert ids(Snapshot(today=TODAY, food_days=days([118, 125, 130, 121]))) == ["protein_on_track"]


def test_undereating_is_flagged_before_anything_else() -> None:
    s = Snapshot(today=TODAY, food_days=days([60, 60, 60], calories=1200))
    assert ids(s)[0] == "calories_well_below"


def test_workout_gap_only_with_a_plan() -> None:
    last = TODAY - timedelta(days=6)
    assert "workout_gap" in ids(Snapshot(today=TODAY, has_plan=True, last_workout=last))
    assert "workout_gap" not in ids(Snapshot(today=TODAY, has_plan=False, last_workout=last))
    assert "workout_gap" not in ids(
        Snapshot(today=TODAY, has_plan=True, last_workout=TODAY - timedelta(days=2))
    )


def test_strength_up_reports_the_biggest_gain() -> None:
    six_weeks = TODAY - timedelta(weeks=5)
    s = Snapshot(
        today=TODAY,
        lifts=[
            Lift("Bench press", [(six_weeks, 60.0), (TODAY, 62.0)]),
            Lift("Leg press", [(six_weeks, 150.0), (TODAY - timedelta(days=1), 162.0)]),
        ],
    )
    insight = next(i for i in evaluate(s) if i.id == "strength_up")
    assert insight.title == "Leg press: estimated 1RM up 8% in 6 weeks"


def test_weight_trend_against_goal() -> None:
    gaining = Snapshot(today=TODAY, goal=FitnessGoal.WEIGHT_LOSS, weekly_rate_kg=0.3)
    assert ids(gaining)[0] == "weight_against_goal"
    on_track = Snapshot(today=TODAY, goal=FitnessGoal.WEIGHT_LOSS, weekly_rate_kg=-0.4)
    assert "weight_against_goal" not in ids(on_track)


def test_at_most_four_insights() -> None:
    s = Snapshot(
        today=TODAY,
        goal=FitnessGoal.WEIGHT_LOSS,
        weekly_rate_kg=0.5,
        food_days=days([50, 50, 50], calories=1200),
        has_plan=True,
        last_workout=TODAY - timedelta(days=9),
        records_last_7_days=2,
        workouts_this_week=3,
        weekly_target=3,
    )
    assert len(evaluate(s)) == 4
