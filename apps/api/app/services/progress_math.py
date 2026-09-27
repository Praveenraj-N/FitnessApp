"""Weight trend maths. Pure functions."""

from collections.abc import Sequence
from datetime import date, timedelta

TREND_WINDOW_DAYS = 7
RATE_WINDOW_DAYS = 28


def moving_average(points: Sequence[tuple[date, float]]) -> list[tuple[date, float, float]]:
    """(date, weight, trend) where trend is the mean of weigh-ins in the 7 days ending that day.

    Daily weight swings by 1-2 kg with water and food; the trend shows the real direction.
    """
    ordered = sorted(points)
    result = []
    for day, weight in ordered:
        window = [w for d, w in ordered if day - timedelta(days=TREND_WINDOW_DAYS - 1) <= d <= day]
        result.append((day, weight, round(sum(window) / len(window), 2)))
    return result


def weekly_rate(trend: Sequence[tuple[date, float]], today: date) -> float | None:
    """Least-squares slope of the trend over the last 28 days, in kg per week.

    None with fewer than 2 points or less than a week of spread (too little to say anything).
    """
    recent = [(d, t) for d, t in trend if d >= today - timedelta(days=RATE_WINDOW_DAYS)]
    if len(recent) < 2 or (recent[-1][0] - recent[0][0]).days < 7:
        return None
    xs = [(d - recent[0][0]).days for d, _ in recent]
    ys = [t for _, t in recent]
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    denominator = sum((x - mean_x) ** 2 for x in xs)
    if denominator == 0:
        return None
    slope_per_day = (
        sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)) / denominator
    )
    return round(slope_per_day * 7, 2)
