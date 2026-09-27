from decimal import Decimal

from app.models.enums import PRType, SetType, TrackingType
from app.services.training_math import (
    SetData,
    SuggestionKind,
    estimated_1rm,
    new_records,
    session_bests,
    suggest_progression,
    total_volume,
)

D = Decimal


def sets(*pairs: tuple[float, int], set_type: SetType = SetType.WORKING) -> list[SetData]:
    return [SetData(D(str(w)), r, set_type) for w, r in pairs]


def test_leg_press_volume_from_the_brief() -> None:
    # 50x15 + 50x15 + 55x10 = 750 + 750 + 550 = 2050 kg (the brief's 1850 is an arithmetic slip).
    assert total_volume(sets((50, 15), (50, 15), (55, 10))) == D(2050)


def test_warmups_do_not_count_toward_volume() -> None:
    warmup = sets((20, 10), set_type=SetType.WARMUP)
    assert total_volume(warmup + sets((50, 10))) == D(500)


def test_epley_estimated_1rm() -> None:
    assert estimated_1rm(D(100), 5) == D("116.7")  # 100 x (1 + 5/30)
    assert estimated_1rm(D(55), 10) == D("73.3")
    assert estimated_1rm(D(100), 1) == D(100)
    assert estimated_1rm(D(100), 13) is None  # unreliable at high reps
    assert estimated_1rm(D(0), 5) is None


def test_session_bests_for_weighted_exercise() -> None:
    bests = {
        c.record_type: c
        for c in session_bests(sets((50, 15), (50, 15), (55, 10)), TrackingType.WEIGHT_REPS)
    }
    assert bests[PRType.MAX_WEIGHT].value == D(55)
    assert bests[PRType.MAX_SET_VOLUME].value == D(750)
    assert bests[PRType.MAX_SESSION_VOLUME].value == D(2050)
    # 50x15 is past the 12-rep limit for a reliable estimate, so only 55x10 counts: 73.3 kg.
    assert bests[PRType.EST_1RM].value == D("73.3")
    assert (bests[PRType.EST_1RM].weight_kg, bests[PRType.EST_1RM].reps) == (D(55), 10)


def test_session_bests_for_bodyweight_and_timed() -> None:
    reps = session_bests([SetData(None, 12), SetData(None, 15)], TrackingType.REPS)
    assert [(c.record_type, c.value) for c in reps] == [(PRType.MAX_REPS, D(15))]
    plank = session_bests([SetData(None, None, duration_seconds=60)], TrackingType.DURATION)
    assert [(c.record_type, c.value) for c in plank] == [(PRType.MAX_DURATION, D(60))]


def test_new_records_only_when_beaten() -> None:
    candidates = session_bests(sets((55, 15)), TrackingType.WEIGHT_REPS)
    previous = {PRType.MAX_WEIGHT: D(55), PRType.MAX_SET_VOLUME: D(750), PRType.EST_1RM: D(80)}
    beaten = {c.record_type: prev for c, prev in new_records(candidates, previous)}
    assert beaten == {PRType.MAX_SET_VOLUME: D(750), PRType.MAX_SESSION_VOLUME: None}


def test_suggest_first_time() -> None:
    s = suggest_progression(
        [], reps_min=8, reps_max=12, increment_kg=D(5), tracking=TrackingType.WEIGHT_REPS
    )
    assert s.kind is SuggestionKind.FIRST_TIME and s.weight_kg is None


def test_suggest_increase_after_hitting_top_of_range() -> None:
    last = sets((50, 15), (50, 15), (50, 15))
    s = suggest_progression(
        [last], reps_min=12, reps_max=15, increment_kg=D(5), tracking=TrackingType.WEIGHT_REPS
    )
    assert s.kind is SuggestionKind.INCREASE
    assert s.weight_kg == D(55)
    assert "Suggested progression" in s.message and "stay at 50 kg" in s.message


def test_suggest_repeat_and_add_reps_like_the_brief_example() -> None:
    # Previous 50x15, 50x15, 50x12 with a 12-15 range: repeat 50 kg, aim for more reps.
    last = sets((50, 15), (50, 15), (50, 12))
    s = suggest_progression(
        [last], reps_min=12, reps_max=15, increment_kg=D(5), tracking=TrackingType.WEIGHT_REPS
    )
    assert s.kind is SuggestionKind.ADD_REPS
    assert s.weight_kg == D(50)


def test_hard_sets_hold_the_weight() -> None:
    last = [SetData(D(60), 12, rpe=D("9.5")) for _ in range(3)]
    s = suggest_progression(
        [last], reps_min=8, reps_max=12, increment_kg=D("2.5"), tracking=TrackingType.WEIGHT_REPS
    )
    assert s.kind is SuggestionKind.ADD_REPS  # top of range but RPE > 8: don't push weight


def test_two_short_sessions_suggest_hold_or_reduce() -> None:
    short = sets((80, 6), (80, 5), (80, 5))
    s = suggest_progression(
        [short, short],
        reps_min=8,
        reps_max=12,
        increment_kg=D("2.5"),
        tracking=TrackingType.WEIGHT_REPS,
    )
    assert s.kind is SuggestionKind.HOLD
    assert "72.5" in s.message


def test_non_weighted_exercises_get_general_advice() -> None:
    s = suggest_progression(
        [], reps_min=10, reps_max=20, increment_kg=D(0), tracking=TrackingType.REPS
    )
    assert s.kind is SuggestionKind.NOT_APPLICABLE
