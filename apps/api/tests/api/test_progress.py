import io
import zipfile
from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from PIL import Image

from tests.conftest import API, PROFILE, ClientFactory, make_premium, signed_in

P = f"{API}/progress"


def today_ist():
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def jpeg(width: int = 640, height: int = 480) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), (90, 140, 200)).save(out, format="JPEG")
    return out.getvalue()


async def member(make_client: ClientFactory, email: str = "tracker@example.com") -> AsyncClient:
    client = await signed_in(make_client, email)
    assert (await client.put(f"{API}/users/me/profile", json=PROFILE)).status_code == 200
    assert (
        await client.post(f"{API}/users/me/goals", json={"source": "calculated"})
    ).status_code == 201
    return client


async def test_measurements_upsert_by_date_and_sync_profile_weight(
    make_client: ClientFactory,
) -> None:
    client = await member(make_client)
    day = today_ist().isoformat()
    first = await client.put(f"{P}/measurements/{day}", json={"weight_kg": 71.23, "waist_cm": 84})
    assert first.status_code == 200
    assert first.json()["data"]["weight_kg"] == 71.2  # stored at 0.1 precision

    # Same date again: updates only the fields sent.
    again = await client.put(f"{P}/measurements/{day}", json={"chest_cm": 98.5})
    assert again.json()["data"] == {
        **again.json()["data"],
        "weight_kg": 71.2,
        "waist_cm": 84,
        "chest_cm": 98.5,
    }
    listed = (await client.get(f"{P}/measurements")).json()["data"]
    assert len(listed) == 1

    me = (await client.get(f"{API}/users/me")).json()["data"]
    assert float(me["profile"]["weight_kg"]) == 71.2

    # An older weigh-in doesn't overwrite the profile's current weight.
    old = (today_ist() - timedelta(days=20)).isoformat()
    await client.put(f"{P}/measurements/{old}", json={"weight_kg": 74})
    me = (await client.get(f"{API}/users/me")).json()["data"]
    assert float(me["profile"]["weight_kg"]) == 71.2


async def test_measurement_validation(make_client: ClientFactory) -> None:
    client = await member(make_client)
    day = today_ist().isoformat()
    assert (await client.put(f"{P}/measurements/{day}", json={})).status_code == 422
    assert (await client.put(f"{P}/measurements/{day}", json={"weight_kg": 5})).status_code == 422
    future = (today_ist() + timedelta(days=2)).isoformat()
    response = await client.put(f"{P}/measurements/{future}", json={"weight_kg": 70})
    assert response.json()["error"]["code"] == "INVALID_DATE"


async def test_weight_trend_and_summary(make_client: ClientFactory) -> None:
    client = await member(make_client)
    for days_ago, weight in [(21, 73.0), (14, 72.4), (7, 71.8), (0, 71.2)]:
        await client.put(
            f"{P}/measurements/{(today_ist() - timedelta(days=days_ago)).isoformat()}",
            json={"weight_kg": weight},
        )
    await client.put(
        f"{P}/measurements/{(today_ist() - timedelta(days=35)).isoformat()}", json={"waist_cm": 88}
    )
    await client.put(f"{P}/measurements/{today_ist().isoformat()}", json={"waist_cm": 85.5})

    series = (await client.get(f"{P}/weight", params={"days": 30})).json()["data"]
    assert [p["weight_kg"] for p in series["points"]] == [73.0, 72.4, 71.8, 71.2]
    assert series["latest_kg"] == 71.2
    assert series["weekly_rate_kg"] == pytest.approx(-0.6, abs=0.01)
    assert series["change_kg"] == pytest.approx(-1.8)
    assert series["goal_type"] == "weight_loss"

    summary = (await client.get(f"{P}/summary")).json()["data"]
    waist = next(m for m in summary["measurements"] if m["field"] == "waist_cm")
    assert (waist["latest"], waist["change_30d"]) == (85.5, -2.5)


async def test_photo_upload_view_download_delete(make_client: ClientFactory) -> None:
    client = await member(make_client)
    upload = await client.post(
        f"{P}/photos",
        data={"pose": "front", "taken_on": today_ist().isoformat()},
        files={"file": ("me.png", jpeg(3000, 4000), "image/png")},  # header lies; content decides
    )
    assert upload.status_code == 201, upload.text
    photo = upload.json()["data"]
    assert (photo["width"], photo["height"]) == (1536, 2048)

    full = await client.get(photo["image_url"])
    assert full.status_code == 200
    assert full.headers["content-type"] == "image/jpeg"
    assert full.headers["cache-control"].startswith("private")
    thumb = await client.get(photo["thumbnail_url"])
    assert max(Image.open(io.BytesIO(thumb.content)).size) == 480
    download = await client.get(photo["download_url"])
    assert "attachment" in download.headers["content-disposition"]

    other = await member(make_client, "stranger@example.com")
    assert (await other.get(photo["image_url"])).status_code == 404
    assert (await other.delete(f"{P}/photos/{photo['id']}")).status_code == 404

    assert len((await client.get(f"{P}/photos")).json()["data"]) == 1
    assert (await client.delete(f"{P}/photos/{photo['id']}")).status_code == 200
    assert (await client.get(photo["image_url"])).status_code == 404


async def test_photo_upload_rejections(make_client: ClientFactory) -> None:
    client = await member(make_client)
    form = {"pose": "side", "taken_on": today_ist().isoformat()}
    fake = await client.post(
        f"{P}/photos", data=form, files={"file": ("x.jpg", b"<svg onload=alert(1)>", "image/jpeg")}
    )
    assert fake.status_code == 400 and fake.json()["error"]["code"] == "INVALID_FILE"
    empty = await client.post(
        f"{P}/photos", data=form, files={"file": ("x.jpg", b"", "image/jpeg")}
    )
    assert empty.status_code == 400
    huge = await client.post(
        f"{P}/photos",
        data=form,
        files={"file": ("x.jpg", b"\xff\xd8\xff" + b"0" * (10 * 1024 * 1024 + 1), "image/jpeg")},
    )
    assert huge.status_code == 413 and huge.json()["error"]["code"] == "FILE_TOO_LARGE"
    bad_pose = await client.post(
        f"{P}/photos", data={**form, "pose": "top"}, files={"file": ("x.jpg", jpeg(), "image/jpeg")}
    )
    assert bad_pose.status_code == 422


async def test_workout_analytics(make_client: ClientFactory) -> None:
    client = await member(make_client)
    await make_premium("tracker@example.com")
    squat = (await client.get(f"{API}/workouts/exercises", params={"q": "back squat"})).json()[
        "data"
    ]["items"][0]
    session = (
        await client.post(f"{API}/workouts/sessions", json={"client_id": str(uuid4())})
    ).json()["data"]
    for n, (w, r) in enumerate([(60, 8), (60, 8), (65, 6)], start=1):
        await client.put(
            f"{API}/workouts/sessions/{session['id']}/sets/{uuid4()}",
            json={"exercise_id": squat["id"], "set_number": n, "weight_kg": w, "reps": r},
        )
    await client.post(f"{API}/workouts/sessions/{session['id']}/complete")

    data = (await client.get(f"{API}/workouts/analytics", params={"weeks": 4})).json()["data"]
    assert len(data["weeks"]) == 4
    assert data["weeks"][-1] == {**data["weeks"][-1], "workouts": 1, "sets": 3, "volume_kg": 1350}
    assert data["muscle_groups"] == [{"slug": "quads", "name": "Quadriceps", "sets": 3}]
    assert data["top_lifts"][0]["exercise"]["name"] == "Back squat"
    assert data["top_lifts"][0]["points"][0]["est_1rm"] == pytest.approx(78.0)  # 65 x (1 + 6/30)


async def test_export_contains_everything(make_client: ClientFactory) -> None:
    client = await member(make_client)
    await client.put(f"{P}/measurements/{today_ist().isoformat()}", json={"weight_kg": 70.5})
    food = (await client.get(f"{API}/nutrition/foods", params={"q": "idli"})).json()["data"][
        "items"
    ][0]
    await client.post(
        f"{API}/nutrition/logs",
        json={
            "food_id": food["id"],
            "quantity": 100,
            "meal_type": "breakfast",
            "log_date": today_ist().isoformat(),
        },
    )
    response = await client.get(f"{API}/users/me/export")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    assert set(archive.namelist()) >= {
        "README.txt",
        "profile.json",
        "food_log.csv",
        "workouts.csv",
        "body_measurements.csv",
    }
    assert "Idli" in archive.read("food_log.csv").decode()
    assert "70.5" in archive.read("body_measurements.csv").decode()

    other = await member(make_client, "other@example.com")
    theirs = zipfile.ZipFile(io.BytesIO((await other.get(f"{API}/users/me/export")).content))
    assert "Idli" not in theirs.read("food_log.csv").decode()
