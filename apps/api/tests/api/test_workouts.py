from datetime import datetime
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient

from tests.conftest import API, PROFILE, ClientFactory, signed_in

W = f"{API}/workouts"


def weekday_ist() -> int:
    return datetime.now(ZoneInfo("Asia/Kolkata")).weekday()


async def athlete(make_client: ClientFactory, email: str = "lifter@example.com") -> AsyncClient:
    client = await signed_in(make_client, email)
    assert (await client.put(f"{API}/users/me/profile", json=PROFILE)).status_code == 200
    return client


async def exercise(client: AsyncClient, q: str) -> dict[str, Any]:
    items = (await client.get(f"{W}/exercises", params={"q": q})).json()["data"]["items"]
    assert items, q
    return items[0]


async def plan_with_today(client: AsyncClient, *exercises: dict[str, Any]) -> dict[str, Any]:
    """A plan whose day for today holds `exercises`, so tests don't depend on the weekday."""
    plan = (await client.post(f"{W}/plans", json={"name": "Test plan"})).json()["data"]
    body = {
        "name": "Leg day",
        "exercises": [
            {"exercise_id": e["id"], "target_sets": 3, "target_reps_min": 10, "target_reps_max": 15}
            for e in exercises
        ],
    }
    response = await client.put(f"{W}/plans/{plan['id']}/days/{weekday_ist()}", json=body)
    assert response.status_code == 200, response.text
    return response.json()["data"]


async def start(client: AsyncClient, plan_day_id: str | None = None) -> dict[str, Any]:
    response = await client.post(
        f"{W}/sessions", json={"client_id": str(uuid4()), "plan_day_id": plan_day_id}
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def log_set(
    client: AsyncClient, session_id: str, exercise_id: str, n: int, weight: float, reps: int
) -> dict[str, Any]:
    response = await client.put(
        f"{W}/sessions/{session_id}/sets/{uuid4()}",
        json={"exercise_id": exercise_id, "set_number": n, "weight_kg": weight, "reps": reps},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


# --- Library and plans ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("bench", "Barbell bench press"),
        ("military press", "Overhead press"),
        ("surya", "Surya namaskar"),
        ("rdl", "Romanian deadlift"),
        ("legpress", "Leg press"),
    ],
)
async def test_exercise_search(make_client: ClientFactory, query: str, expected: str) -> None:
    client = await athlete(make_client)
    names = [
        e["name"]
        for e in (await client.get(f"{W}/exercises", params={"q": query})).json()["data"]["items"]
    ]
    assert expected in names[:3], names


async def test_exercise_filters_and_detail(make_client: ClientFactory) -> None:
    client = await athlete(make_client)
    quads = (
        await client.get(f"{W}/exercises", params={"muscle": "quads", "equipment": "machine"})
    ).json()["data"]
    assert quads["total"] >= 3
    assert all(
        e["primary_muscle"]["slug"] == "quads" and e["equipment"] == "machine"
        for e in quads["items"]
    )
    detail = (await client.get(f"{W}/exercises/deadlift")).json()["data"]
    assert detail["instructions"] and detail["safety_notes"]
    assert {m["slug"] for m in detail["secondary_muscles"]} >= {"glutes", "lower-back"}


async def test_templates_are_full_weeks(make_client: ClientFactory) -> None:
    client = await athlete(make_client)
    templates = (await client.get(f"{W}/templates")).json()["data"]
    assert sorted(t["training_days"] for t in templates) == [3, 4, 5, 6]
    assert all(len(t["days"]) == 7 for t in templates)


async def test_copy_template_edit_and_activate(make_client: ClientFactory) -> None:
    client = await athlete(make_client)
    template = next(
        t for t in (await client.get(f"{W}/templates")).json()["data"] if t["training_days"] == 4
    )
    first = (await client.post(f"{W}/plans", json={"template_id": template["id"]})).json()["data"]
    assert first["is_active"] and first["name"] == template["name"] and not first["is_template"]
    assert [d["name"] for d in first["days"]][:2] == ["Upper A", "Lower A"]

    squat = await exercise(client, "back squat")
    edited = await client.put(
        f"{W}/plans/{first['id']}/days/6",
        json={
            "name": "Sunday squats",
            "exercises": [
                {
                    "exercise_id": squat["id"],
                    "target_sets": 5,
                    "target_reps_min": 5,
                    "target_reps_max": 5,
                }
            ],
        },
    )
    sunday = edited.json()["data"]["days"][6]
    assert (sunday["name"], sunday["is_rest_day"], sunday["exercises"][0]["target_sets"]) == (
        "Sunday squats",
        False,
        5,
    )
    assert edited.json()["data"]["training_days"] == 5

    bad = await client.put(
        f"{W}/plans/{first['id']}/days/6",
        json={
            "name": "x",
            "exercises": [
                {"exercise_id": squat["id"], "target_reps_min": 10, "target_reps_max": 5}
            ],
        },
    )
    assert bad.status_code == 422

    second = (await client.post(f"{W}/plans", json={"name": "Other", "activate": True})).json()[
        "data"
    ]
    plans = {p["id"]: p for p in (await client.get(f"{W}/plans")).json()["data"]}
    assert plans[second["id"]]["is_active"] and not plans[first["id"]]["is_active"]
    await client.post(f"{W}/plans/{first['id']}/activate")
    plans = {p["id"]: p for p in (await client.get(f"{W}/plans")).json()["data"]}
    assert plans[first["id"]]["is_active"] and not plans[second["id"]]["is_active"]

    other = await athlete(make_client, "other@example.com")
    assert (await other.get(f"{W}/plans/{first['id']}")).status_code == 404
    assert (await other.delete(f"{W}/plans/{first['id']}")).status_code == 404


# --- Sessions ---------------------------------------------------------------------------------


async def test_full_session_volume_records_and_achievements(make_client: ClientFactory) -> None:
    client = await athlete(make_client)
    leg_press = await exercise(client, "leg press")
    plan = await plan_with_today(client, leg_press)
    day = plan["days"][weekday_ist()]

    today = (await client.get(f"{W}/today")).json()["data"]
    assert today["day"]["name"] == "Leg day"
    assert today["exercises"][0]["suggestion"]["kind"] == "first_time"

    client_id = str(uuid4())
    first = await client.post(
        f"{W}/sessions", json={"client_id": client_id, "plan_day_id": day["id"]}
    )
    assert first.status_code == 201
    session = first.json()["data"]
    assert session["name"] == "Leg day"
    assert [e["exercise"]["name"] for e in session["exercises"]] == ["Leg press"]
    assert session["exercises"][0]["target"]["reps_min"] == 10

    retry = await client.post(
        f"{W}/sessions", json={"client_id": client_id, "plan_day_id": day["id"]}
    )
    assert retry.status_code == 200 and retry.json()["data"]["id"] == session["id"]
    another = await client.post(f"{W}/sessions", json={"client_id": str(uuid4())})
    assert another.status_code == 409
    assert another.json()["error"]["code"] == "ACTIVE_SESSION_EXISTS"

    # The brief's example: 50x15, 50x15, 55x10.
    for n, (w, r) in enumerate([(50, 15), (50, 15), (55, 10)], start=1):
        result = await log_set(client, session["id"], leg_press["id"], n, w, r)
        assert result["beats"] == []  # nothing to beat the first time

    done = await client.post(f"{W}/sessions/{session['id']}/complete")
    assert done.status_code == 200, done.text
    summary = done.json()["data"]
    assert summary["session"]["total_volume_kg"] == 2050
    assert summary["sets_count"] == 3
    assert summary["new_records"] == []  # first session sets baselines, not "records"
    assert [a["code"] for a in summary["achievements"]] == ["first-workout"]

    # Second session: suggestion builds on last time; beating a best is flagged live and recorded.
    second = await start(client, day["id"])
    block = second["exercises"][0]
    assert block["previous"]["session_id"] == session["id"]
    assert [s["weight_kg"] for s in block["previous"]["sets"]] == [50, 50, 55]
    assert block["suggestion"]["kind"] == "add_reps"
    assert block["suggestion"]["weight_kg"] == 55

    live = await log_set(client, second["id"], leg_press["id"], 1, 55, 15)
    assert "max_set_volume" in live["beats"]
    finished = (await client.post(f"{W}/sessions/{second['id']}/complete")).json()["data"]
    beaten = {r["record_type"]: r for r in finished["new_records"]}
    assert beaten["max_set_volume"]["value"] == 825
    assert beaten["max_set_volume"]["previous_value"] == 750
    assert "max_weight" not in beaten  # 55 kg ties, doesn't beat
    assert "first-pr" in [a["code"] for a in finished["achievements"]]

    history = (await client.get(f"{W}/history")).json()["data"]
    assert history["total"] == 2
    assert history["items"][0]["records_count"] >= 1
    assert history["items"][1]["exercise_names"] == ["Leg press"]

    per_exercise = (await client.get(f"{W}/exercises/leg-press/history")).json()["data"]
    assert len(per_exercise["sessions"]) == 2
    assert per_exercise["sessions"][1]["est_1rm"] == pytest.approx(73.3)
    records = (await client.get(f"{W}/records")).json()["data"]
    assert records["timeline"][0]["exercise_name"] == "Leg press"

    week = (await client.get(f"{W}/today")).json()["data"]["week"]
    assert week["completed"] == 2
    achievements = {a["code"]: a for a in (await client.get(f"{API}/achievements")).json()["data"]}
    assert achievements["first-workout"]["unlocked_at"] is not None
    assert achievements["workouts-10"]["progress"] == 2


async def test_sets_are_idempotent_and_validated(make_client: ClientFactory) -> None:
    client = await athlete(make_client)
    bench = await exercise(client, "barbell bench press")
    plank = await exercise(client, "plank")
    session = await start(client)
    set_id = str(uuid4())
    body = {"exercise_id": bench["id"], "set_number": 1, "weight_kg": 40, "reps": 8}
    for _ in range(2):  # a retried request after a dropped connection
        assert (
            await client.put(f"{W}/sessions/{session['id']}/sets/{set_id}", json=body)
        ).status_code == 200
    body["reps"] = 10
    await client.put(f"{W}/sessions/{session['id']}/sets/{set_id}", json=body)
    current = (await client.get(f"{W}/sessions/{session['id']}")).json()["data"]
    sets = current["exercises"][0]["sets"]
    assert [(s["id"], s["reps"]) for s in sets] == [(set_id, 10)]

    no_reps = await client.put(
        f"{W}/sessions/{session['id']}/sets/{uuid4()}",
        json={"exercise_id": bench["id"], "set_number": 2, "weight_kg": 40},
    )
    assert no_reps.status_code == 422 and no_reps.json()["error"]["code"] == "INVALID_SET"
    timed = await client.put(
        f"{W}/sessions/{session['id']}/sets/{uuid4()}",
        json={"exercise_id": plank["id"], "set_number": 1, "duration_seconds": 60},
    )
    assert timed.status_code == 200

    remove = await client.patch(
        f"{W}/sessions/{session['id']}", json={"exercise_ids": [plank["id"]]}
    )
    assert remove.status_code == 409 and remove.json()["error"]["code"] == "EXERCISE_HAS_SETS"

    await client.post(f"{W}/sessions/{session['id']}/complete")
    late = await client.put(
        f"{W}/sessions/{session['id']}/sets/{uuid4()}", json={**body, "set_number": 3}
    )
    assert late.status_code == 409 and late.json()["error"]["code"] == "SESSION_COMPLETED"


async def test_empty_workout_cannot_be_completed_and_can_be_discarded(
    make_client: ClientFactory,
) -> None:
    client = await athlete(make_client)
    session = await start(client)
    empty = await client.post(f"{W}/sessions/{session['id']}/complete")
    assert empty.status_code == 422 and empty.json()["error"]["code"] == "EMPTY_WORKOUT"
    assert (await client.delete(f"{W}/sessions/{session['id']}")).status_code == 200
    assert (await client.get(f"{W}/sessions/active")).json()["data"] is None


async def test_add_exercise_to_session(make_client: ClientFactory) -> None:
    client = await athlete(make_client)
    curl = await exercise(client, "hammer curl")
    session = await start(client)
    updated = await client.patch(
        f"{W}/sessions/{session['id']}", json={"exercise_ids": [curl["id"]]}
    )
    assert [e["exercise"]["name"] for e in updated.json()["data"]["exercises"]] == ["Hammer curl"]


async def test_sessions_and_custom_exercises_are_private(make_client: ClientFactory) -> None:
    alice = await athlete(make_client, "alice@example.com")
    custom = await alice.post(
        f"{W}/exercises",
        json={"name": "Mudgar swing", "primary_muscle": "shoulders", "equipment": "other"},
    )
    assert custom.status_code == 201
    session = await start(alice)

    bob = await athlete(make_client, "bob@example.com")
    assert (await bob.get(f"{W}/sessions/{session['id']}")).status_code == 404
    hijack = await bob.put(
        f"{W}/sessions/{session['id']}/sets/{uuid4()}",
        json={
            "exercise_id": custom.json()["data"]["id"],
            "set_number": 1,
            "weight_kg": 5,
            "reps": 5,
        },
    )
    assert hijack.status_code == 404
    names = [
        e["name"]
        for e in (await bob.get(f"{W}/exercises", params={"q": "mudgar"})).json()["data"]["items"]
    ]
    assert "Mudgar swing" not in names
    assert (await bob.get(f"{W}/exercises/{custom.json()['data']['slug']}")).status_code == 404


async def test_deleting_a_session_removes_its_records(make_client: ClientFactory) -> None:
    client = await athlete(make_client)
    squat = await exercise(client, "back squat")
    for weight in (60, 70):
        s = await start(client)
        await log_set(client, s["id"], squat["id"], 1, weight, 5)
        await client.post(f"{W}/sessions/{s['id']}/complete")
    timeline = (await client.get(f"{W}/records")).json()["data"]["timeline"]
    beaten = {r["record_type"]: r["value"] for r in timeline}
    assert beaten["max_weight"] == 70 and beaten["est_1rm"] == pytest.approx(81.7)
    latest = (await client.get(f"{W}/history")).json()["data"]["items"][0]["id"]
    await client.delete(f"{W}/sessions/{latest}")
    assert (await client.get(f"{W}/records")).json()["data"]["timeline"] == []
