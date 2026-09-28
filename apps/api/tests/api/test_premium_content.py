import csv
import io
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient

from app.jobs.queue import get_job_queue
from app.models.enums import ReportType
from app.services.report_service import period_for
from tests.conftest import API, PROFILE, ClientFactory, make_premium, signed_in

M = f"{API}/meal-plans"
R = f"{API}/reports"


def today() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


async def member(make_client: ClientFactory, email: str, premium: bool) -> AsyncClient:
    client = await signed_in(make_client, email)
    assert (await client.put(f"{API}/users/me/profile", json=PROFILE)).status_code == 200
    assert (
        await client.post(f"{API}/users/me/goals", json={"source": "calculated"})
    ).status_code == 201
    if premium:
        await make_premium(email)
    return client


# --- Meal plans -------------------------------------------------------------------------------


async def test_plans_list_with_computed_nutrition_and_premium_locks(
    make_client: ClientFactory,
) -> None:
    free = await member(make_client, "free@example.com", premium=False)
    plans = (await free.get(M)).json()["data"]
    by_slug = {p["slug"]: p for p in plans}
    assert len(plans) == 5
    assert by_slug["south-indian-veg-balanced"]["locked"] is False
    assert by_slug["non-veg-muscle-gain"]["locked"] is True
    assert all(p["average"]["calories"] > 1200 for p in plans)
    assert [p["slug"] for p in (await free.get(M, params={"diet": "vegan"})).json()["data"]] == [
        "vegan-balanced"
    ]

    detail = (await free.get(f"{M}/south-indian-veg-balanced")).json()["data"]
    assert len(detail["days"]) == 7
    first = detail["days"][0]
    idli = next(i for i in first["items"] if i["food"]["name"] == "Idli")
    assert idli["serving_label"] == "1 piece" and idli["quantity"] == 4 and idli["grams"] == 152
    assert first["totals"]["calories"] == pytest.approx(
        sum(i["calories"] for i in first["items"]), abs=0.5
    )

    locked = await free.get(f"{M}/non-veg-muscle-gain")
    assert locked.status_code == 403 and locked.json()["error"]["code"] == "PREMIUM_REQUIRED"
    follow = await free.post(f"{M}/south-indian-veg-balanced/follow")
    assert follow.status_code == 403


async def test_follow_swap_and_log_a_planned_meal(make_client: ClientFactory) -> None:
    client = await member(make_client, "planner@example.com", premium=True)
    followed = (await client.post(f"{M}/north-indian-veg-high-protein/follow")).json()["data"]
    assert followed["today_index"] == 0
    day = followed["detail"]["days"][0]
    paneer = next(i for i in day["items"] if i["food"]["name"] == "Paneer")

    tofu = (await client.get(f"{API}/nutrition/foods", params={"q": "tofu"})).json()["data"][
        "items"
    ][0]
    swapped = await client.put(
        f"{M}/following/{followed['id']}/substitutions/{paneer['id']}",
        json={"food_id": tofu["id"], "quantity": 100},
    )
    assert swapped.status_code == 200, swapped.text
    new_item = next(
        i for i in swapped.json()["data"]["detail"]["days"][0]["items"] if i["id"] == paneer["id"]
    )
    assert new_item["food"]["name"] == tofu["name"] and new_item["swapped_from"] == "Paneer"
    assert new_item["calories"] == pytest.approx(
        tofu["calories_per_100"],
        abs=0.1,
    )

    logged = await client.post(
        f"{M}/following/{followed['id']}/log",
        json={"day_index": 0, "meal_type": "dinner", "log_date": today().isoformat()},
    )
    assert logged.status_code == 201, logged.text
    names = {e["food_name"] for e in logged.json()["data"]}
    assert tofu["name"] in names and "Paneer" not in names
    diary = (
        await client.get(f"{API}/nutrition/diary", params={"date": today().isoformat()})
    ).json()["data"]
    dinner = next(m for m in diary["meals"] if m["meal_type"] == "dinner")
    assert all(e["source"] == "meal_plan" for e in dinner["entries"])

    # One plan at a time; the current one is what /following returns.
    await client.post(f"{M}/vegan-balanced/follow")
    current = (await client.get(f"{M}/following")).json()["data"]
    assert current["detail"]["plan"]["slug"] == "vegan-balanced"
    stranger = await member(make_client, "stranger@example.com", premium=True)
    assert (await stranger.delete(f"{M}/following/{current['id']}")).status_code == 404
    assert (await client.delete(f"{M}/following/{current['id']}")).status_code == 200
    assert (await client.get(f"{M}/following")).json()["data"] is None


# --- Reports ----------------------------------------------------------------------------------


def test_report_periods() -> None:
    monday = date(2026, 9, 28)
    assert period_for(ReportType.WEEKLY, monday, None) == (date(2026, 9, 21), date(2026, 9, 27))
    assert period_for(ReportType.WEEKLY, monday, date(2026, 9, 30)) == (monday, date(2026, 10, 4))
    assert period_for(ReportType.MONTHLY, monday, None) == (date(2026, 8, 1), date(2026, 8, 31))
    assert period_for(ReportType.MONTHLY, date(2026, 3, 5), date(2024, 2, 10)) == (
        date(2024, 2, 1),
        date(2024, 2, 29),
    )


async def test_reports_pdf_and_csv_from_real_logs(make_client: ClientFactory) -> None:
    free = await member(make_client, "nopremium@example.com", premium=False)
    refused = await free.post(R, json={"type": "weekly"})
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "PREMIUM_REQUIRED"

    client = await member(make_client, "reporter@example.com", premium=True)
    idli = (await client.get(f"{API}/nutrition/foods", params={"q": "idli"})).json()["data"][
        "items"
    ][0]
    await client.post(
        f"{API}/nutrition/logs",
        json={
            "food_id": idli["id"],
            "quantity": 150,
            "meal_type": "breakfast",
            "log_date": today().isoformat(),
        },
    )
    await client.put(f"{API}/progress/measurements/{today().isoformat()}", json={"weight_kg": 71.4})

    this_week = today().isoformat()
    pdf = (
        await client.post(R, json={"type": "weekly", "format": "pdf", "period_start": this_week})
    ).json()["data"]
    csv_report = (
        await client.post(R, json={"type": "weekly", "format": "csv", "period_start": this_week})
    ).json()["data"]
    assert pdf["status"] == "pending"
    await get_job_queue().drain()

    listed = {r["id"]: r for r in (await client.get(R)).json()["data"]}
    assert listed[pdf["id"]]["status"] == "completed"
    body = await client.get(f"{R}/{pdf['id']}/download")
    assert body.status_code == 200 and body.content.startswith(b"%PDF")
    assert body.headers["content-type"] == "application/pdf"

    text = (await client.get(f"{R}/{csv_report['id']}/download")).content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0][0] == "FitTrack AI"
    logged = [r for r in rows if r and r[0] == today().isoformat() and len(r) == 7]
    assert logged and float(logged[0][1]) == pytest.approx(
        round(float(idli["calories_per_100"]) * 1.5)
    )
    assert [today().isoformat(), "71.4"] in rows

    stranger = await member(make_client, "stranger2@example.com", premium=True)
    assert (await stranger.get(f"{R}/{pdf['id']}/download")).status_code == 404

    future = (today() + timedelta(days=40)).isoformat()
    assert (
        await client.post(R, json={"type": "monthly", "period_start": future})
    ).status_code == 422
