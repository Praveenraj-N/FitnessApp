from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from httpx import AsyncClient

from app.core.config import get_settings
from app.database.session import SessionFactory
from app.integrations.email.base import EmailMessage
from app.services import notification_service
from tests.api.test_workouts import W, athlete, exercise, log_set, plan_with_today, start
from tests.conftest import API, ClientFactory

N = f"{API}/notifications"
IST = ZoneInfo("Asia/Kolkata")


def ist(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=IST).astimezone(UTC)


async def reminders(at: datetime) -> tuple[int, list[EmailMessage]]:
    emails: list[EmailMessage] = []
    async with SessionFactory() as db:
        sent = await notification_service.send_due_reminders(db, get_settings(), emails, now=at)
    return sent, emails


async def items(client: AsyncClient) -> list[dict]:
    return (await client.get(N)).json()["data"]["items"]


async def test_preferences_have_defaults_and_only_reminders_can_be_emailed(
    make_client: ClientFactory,
) -> None:
    client = await athlete(make_client)
    prefs = {p["type"]: p for p in (await client.get(f"{N}/preferences")).json()["data"]}
    assert prefs["meal_reminder"] == {
        "type": "meal_reminder",
        "in_app": True,
        "email": False,
        "local_time": "20:00:00",
        "is_reminder": True,
    }
    assert prefs["weigh_in_reminder"]["in_app"] is False
    assert prefs["pr"]["is_reminder"] is False

    body = {
        "preferences": [
            {"type": "meal_reminder", "in_app": True, "email": True, "local_time": "13:30"},
            {"type": "pr", "in_app": False, "email": True},
        ]
    }
    updated = {
        p["type"]: p for p in (await client.put(f"{N}/preferences", json=body)).json()["data"]
    }
    assert updated["meal_reminder"]["email"] is True
    assert updated["meal_reminder"]["local_time"] == "13:30:00"
    assert updated["pr"] == {**prefs["pr"], "in_app": False}  # email refused for events


async def test_meal_reminder_is_sent_once_in_its_window_and_only_if_nothing_is_logged(
    make_client: ClientFactory,
) -> None:
    client = await athlete(make_client)
    today = datetime.now(IST).date()

    assert await reminders(ist(today, 19, 59)) == (0, [])  # before the time
    assert await reminders(ist(today, 23, 30)) == (0, [])  # window has passed
    sent, emails = await reminders(ist(today, 20, 15))
    assert sent == 1 and emails == []  # email is off by default
    assert (await reminders(ist(today, 21, 0)))[0] == 0  # once per day

    [note] = await items(client)
    assert note["type"] == "meal_reminder" and note["link"] == "/nutrition"
    assert (await client.get(f"{N}/unread-count")).json()["data"] == {"unread": 1}


async def test_no_meal_reminder_after_logging_food(make_client: ClientFactory) -> None:
    client = await athlete(make_client)
    today = datetime.now(IST).date()
    foods = (await client.get(f"{API}/nutrition/foods", params={"q": "idli"})).json()["data"]
    logged = await client.post(
        f"{API}/nutrition/logs",
        json={
            "food_id": foods["items"][0]["id"],
            "quantity": 100,
            "meal_type": "breakfast",
            "log_date": today.isoformat(),
        },
    )
    assert logged.status_code == 201, logged.text
    assert (await reminders(ist(today, 20, 5)))[0] == 0


async def test_emailed_reminders_need_a_verified_address(make_client: ClientFactory) -> None:
    client = await athlete(make_client)
    await client.put(
        f"{N}/preferences",
        json={"preferences": [{"type": "meal_reminder", "in_app": False, "email": True}]},
    )
    today = datetime.now(IST).date()
    sent, emails = await reminders(ist(today, 20, 30))
    assert sent == 1 and len(emails) == 1
    assert emails[0].subject.startswith("Reminder") and "/nutrition" in emails[0].text
    # Email-only reminders aren't shown as unread in the app.
    assert (await client.get(f"{N}/unread-count")).json()["data"] == {"unread": 0}


async def test_workout_reminder_only_on_planned_days_without_a_workout(
    make_client: ClientFactory,
) -> None:
    client = await athlete(make_client)
    today = datetime.now(IST).date()
    assert (await reminders(ist(today, 18, 30)))[0] == 0  # no plan, so no workout reminder
    squat = await exercise(client, "squat")
    await plan_with_today(client, squat)
    sent, _ = await reminders(ist(today, 18, 30))
    assert sent == 1
    assert (await items(client))[0]["type"] == "workout_reminder"


async def test_records_and_achievements_notify_and_can_be_marked_read(
    make_client: ClientFactory,
) -> None:
    client = await athlete(make_client)
    bench = await exercise(client, "bench")
    session = await start(client)
    await log_set(client, session["id"], bench["id"], 1, 60, 8)
    done = await client.post(f"{W}/sessions/{session['id']}/complete")
    assert done.status_code == 200, done.text

    notes = await items(client)
    kinds = {n["type"] for n in notes}
    assert "pr" in kinds and "achievement" in kinds
    pr = next(n for n in notes if n["type"] == "pr")
    assert "Barbell bench press" in pr["body"]

    other = await athlete(make_client, "someone@example.com")
    assert (await other.post(f"{N}/{pr['id']}/read")).status_code == 404
    assert (await client.post(f"{N}/{pr['id']}/read")).status_code == 200
    unread = (await client.get(f"{N}/unread-count")).json()["data"]["unread"]
    assert unread == len(notes) - 1
    await client.post(f"{N}/read-all")
    assert (await client.get(f"{N}/unread-count")).json()["data"] == {"unread": 0}


async def test_turned_off_events_are_not_created(make_client: ClientFactory) -> None:
    client = await athlete(make_client)
    await client.put(
        f"{N}/preferences",
        json={
            "preferences": [
                {"type": "pr", "in_app": False},
                {"type": "achievement", "in_app": False},
            ]
        },
    )
    bench = await exercise(client, "bench")
    session = await start(client)
    await log_set(client, session["id"], bench["id"], 1, 60, 8)
    await client.post(f"{W}/sessions/{session['id']}/complete")
    assert await items(client) == []
