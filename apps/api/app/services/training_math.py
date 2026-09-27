"""Training calculations. Pure functions, no I/O.

Volume = weight x reps over working sets (warm-ups excluded). Estimated 1RM uses Epley and is
only reported for 1-12 reps, where it is reasonably reliable. Progression is a suggestion,
never an instruction (docs/ARCHITECTURE.md §8).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from app.models.enums import PRType, SetType, TrackingType

EST_1RM_MAX_REPS = 12
_ONE_DP = Decimal("0.1")


@dataclass(frozen=True)
class SetData:
    weight_kg: Decimal | None
    reps: int | None
    set_type: SetType = SetType.WORKING
    duration_seconds: int | None = None
    distance_m: Decimal | None = None
    rpe: Decimal | None = None


def counts_toward_volume(s: SetData) -> bool:
    return s.set_type is not SetType.WARMUP


def set_volume(s: SetData) -> Decimal:
    if s.weight_kg is None or s.reps is None or not counts_toward_volume(s):
        return Decimal(0)
    return s.weight_kg * s.reps


def total_volume(sets: Iterable[SetData]) -> Decimal:
    """Total volume = Σ(weight x reps) over working sets."""
    return sum((set_volume(s) for s in sets), Decimal(0))


def estimated_1rm(weight_kg: Decimal | None, reps: int | None) -> Decimal | None:
    """Epley: weight x (1 + reps / 30). An estimate, only for 1-12 reps."""
    if weight_kg is None or reps is None or weight_kg <= 0 or not 1 <= reps <= EST_1RM_MAX_REPS:
        return None
    if reps == 1:
        return weight_kg.quantize(_ONE_DP)
    value = weight_kg * (1 + Decimal(reps) / 30)
    return value.quantize(_ONE_DP, rounding=ROUND_HALF_UP)


# --- Personal records -------------------------------------------------------------------------


@dataclass(frozen=True)
class RecordCandidate:
    record_type: PRType
    value: Decimal
    set_index: int | None  # index into the session's sets; None for session-level records
    weight_kg: Decimal | None = None
    reps: int | None = None


def session_bests(sets: Sequence[SetData], tracking: TrackingType) -> list[RecordCandidate]:
    """The best value of each record type in one session's sets for one exercise."""
    best: dict[PRType, RecordCandidate] = {}

    def offer(candidate: RecordCandidate) -> None:
        current = best.get(candidate.record_type)
        if current is None or candidate.value > current.value:
            best[candidate.record_type] = candidate

    for i, s in enumerate(sets):
        if not counts_toward_volume(s):
            continue
        if tracking is TrackingType.WEIGHT_REPS and s.weight_kg and s.reps:
            offer(RecordCandidate(PRType.MAX_WEIGHT, s.weight_kg, i, s.weight_kg, s.reps))
            one_rm = estimated_1rm(s.weight_kg, s.reps)
            if one_rm is not None:
                offer(RecordCandidate(PRType.EST_1RM, one_rm, i, s.weight_kg, s.reps))
            offer(RecordCandidate(PRType.MAX_SET_VOLUME, set_volume(s), i, s.weight_kg, s.reps))
        elif tracking is TrackingType.REPS and s.reps:
            offer(RecordCandidate(PRType.MAX_REPS, Decimal(s.reps), i, s.weight_kg, s.reps))
        elif tracking is TrackingType.DURATION and s.duration_seconds:
            offer(RecordCandidate(PRType.MAX_DURATION, Decimal(s.duration_seconds), i))
        elif tracking is TrackingType.DISTANCE_DURATION and s.distance_m:
            offer(RecordCandidate(PRType.MAX_DISTANCE, s.distance_m, i))

    if tracking is TrackingType.WEIGHT_REPS:
        volume = total_volume(sets)
        if volume > 0:
            offer(RecordCandidate(PRType.MAX_SESSION_VOLUME, volume, None))
    return list(best.values())


def new_records(
    candidates: Sequence[RecordCandidate], previous_bests: dict[PRType, Decimal]
) -> list[tuple[RecordCandidate, Decimal | None]]:
    """Candidates that beat the previous best (or set the first value), with that previous best."""
    return [
        (c, previous_bests.get(c.record_type))
        for c in candidates
        if c.record_type not in previous_bests or c.value > previous_bests[c.record_type]
    ]


# --- Suggested progression --------------------------------------------------------------------


class SuggestionKind(StrEnum):
    FIRST_TIME = "first_time"
    INCREASE = "increase"
    ADD_REPS = "add_reps"
    HOLD = "hold"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True)
class Suggestion:
    kind: SuggestionKind
    weight_kg: Decimal | None
    reps_min: int
    reps_max: int
    message: str


def _round_to(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return value.quantize(Decimal("0.5"))
    return (value / step).quantize(Decimal(1), rounding=ROUND_HALF_UP) * step


def _fmt(weight: Decimal) -> str:
    return f"{weight.normalize():f}"


def suggest_progression(
    recent_sessions: Sequence[Sequence[SetData]],
    *,
    reps_min: int,
    reps_max: int,
    increment_kg: Decimal,
    tracking: TrackingType,
) -> Suggestion:
    """Double progression: reach the top of the rep range on every working set, then add weight.

    `recent_sessions` is newest first, each the working sets of that exercise in one session.
    """
    if tracking is not TrackingType.WEIGHT_REPS:
        return Suggestion(
            SuggestionKind.NOT_APPLICABLE,
            None,
            reps_min,
            reps_max,
            "Try to beat last time by a little: one more rep, a few more seconds or a bit further.",
        )

    sessions = [
        [s for s in session if counts_toward_volume(s) and s.weight_kg and s.reps]
        for session in recent_sessions
    ]
    sessions = [s for s in sessions if s]
    if not sessions:
        return Suggestion(
            SuggestionKind.FIRST_TIME,
            None,
            reps_min,
            reps_max,
            f"First time: choose a weight you can lift for {reps_min}-{reps_max} reps with good "
            "form, leaving one or two reps in reserve.",
        )

    last = sessions[0]
    # Base the suggestion on the heaviest weight used for working sets last time.
    top_weight = max(s.weight_kg for s in last if s.weight_kg is not None)
    top_sets = [s for s in last if s.weight_kg == top_weight]
    rpes = [s.rpe for s in top_sets if s.rpe is not None]
    easy_enough = not rpes or (sum(rpes) / len(rpes)) <= 8

    if all((s.reps or 0) >= reps_max for s in top_sets) and easy_enough:
        step = increment_kg if increment_kg > 0 else Decimal("2.5")
        new_weight = _round_to(top_weight + step, step)
        return Suggestion(
            SuggestionKind.INCREASE,
            new_weight,
            reps_min,
            reps_max,
            f"You hit {reps_max} reps on every set at {_fmt(top_weight)} kg. Suggested "
            f"progression: try {_fmt(new_weight)} kg for {reps_min}+ reps, or stay at "
            f"{_fmt(top_weight)} kg if it doesn't feel right today.",
        )

    def fell_short(session: Sequence[SetData]) -> bool:
        heaviest = max(s.weight_kg for s in session if s.weight_kg is not None)
        return any((s.reps or 0) < reps_min for s in session if s.weight_kg == heaviest)

    if len(sessions) >= 2 and fell_short(sessions[0]) and fell_short(sessions[1]):
        lighter = _round_to(top_weight * Decimal("0.9"), increment_kg or Decimal("2.5"))
        return Suggestion(
            SuggestionKind.HOLD,
            top_weight,
            reps_min,
            reps_max,
            f"Reps have been under {reps_min} for two sessions. Suggested progression: stay at "
            f"{_fmt(top_weight)} kg, or drop to about {_fmt(lighter)} kg and build back up. "
            "Sleep, food and rest days matter here too.",
        )

    best_reps = max(s.reps or 0 for s in top_sets)
    return Suggestion(
        SuggestionKind.ADD_REPS,
        top_weight,
        reps_min,
        reps_max,
        f"Suggested progression: repeat {_fmt(top_weight)} kg and aim for one more rep than "
        f"last time (best was {best_reps}), working towards {reps_max} on every set.",
    )
