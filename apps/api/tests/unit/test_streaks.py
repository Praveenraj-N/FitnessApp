from datetime import date, timedelta

from app.services.streaks import week_start, weekly_streak

# Wednesday 30 September 2026
TODAY = date(2026, 9, 30)


def days(*offsets: int) -> list[date]:
    return [TODAY - timedelta(days=o) for o in offsets]


def test_week_starts_on_monday() -> None:
    assert week_start(TODAY) == date(2026, 9, 28)
    assert week_start(date(2026, 9, 28)) == date(2026, 9, 28)


def test_streak_counts_weeks_meeting_target() -> None:
    # Last week: Mon, Wed, Fri. The week before: Mon, Wed, Fri. This week: Mon only.
    history = days(2) + days(9, 7, 5) + days(16, 14, 12)
    this_week, streak = weekly_streak(history, TODAY, target=3)
    assert this_week == 1
    assert streak == 2  # this week isn't done yet, so it doesn't break the streak


def test_current_week_counts_once_target_is_met() -> None:
    history = days(2, 1, 0) + days(9, 7, 5)
    assert weekly_streak(history, TODAY, target=3) == (3, 2)


def test_a_short_week_breaks_the_streak() -> None:
    history = days(9, 7, 5) + days(16) + days(23, 21, 19)
    assert weekly_streak(history, TODAY, target=3) == (0, 1)


def test_no_workouts() -> None:
    assert weekly_streak([], TODAY, target=3) == (0, 0)
