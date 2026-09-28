import re
from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, update

from app.database.session import SessionFactory
from app.main import app
from app.models.content import Announcement
from app.models.enums import FoodSource, UserRole
from app.models.nutrition import FoodItem
from app.models.user import User
from app.models.workouts import Exercise
from tests.conftest import API, PASSWORD, PROFILE, ClientFactory, login, signed_in

A = f"{API}/admin"


@pytest.fixture(autouse=True)
async def remove_admin_catalog_data() -> AsyncIterator[None]:
    """Foods, exercises and announcements made here are shared data: delete them afterwards."""
    yield
    async with SessionFactory() as db:
        await db.execute(delete(Announcement))
        await db.execute(delete(FoodItem).where(FoodItem.source == FoodSource.ADMIN))
        await db.execute(delete(Exercise).where(Exercise.slug == "mudgar-swing"))
        await db.commit()


async def with_role(make_client: ClientFactory, email: str, role: UserRole) -> AsyncClient:
    client = await signed_in(make_client, email)
    assert (await client.put(f"{API}/users/me/profile", json=PROFILE)).status_code == 200
    async with SessionFactory() as db:
        await db.execute(update(User).where(User.email == email).values(role=role))
        await db.commit()
    return client


async def audit_actions(admin: AsyncClient) -> set[str]:
    rows = (await admin.get(f"{A}/audit-logs", params={"action": "admin.", "limit": 100})).json()[
        "data"
    ]["items"]
    return {r["action"] for r in rows}


def admin_routes() -> list[tuple[str, str]]:
    """Every admin operation, from the OpenAPI schema, so a new route can't be missed."""
    out = []
    for path, operations in app.openapi()["paths"].items():
        if path.startswith(f"{API}/admin"):
            concrete = re.sub(r"\{[^}]+\}", "01a0e000-0000-7000-8000-000000000000", path)
            out += [(method.upper(), concrete) for method in operations]
    return sorted(out)


async def test_every_admin_route_requires_the_admin_role(make_client: ClientFactory) -> None:
    routes = admin_routes()
    assert len(routes) >= 20
    anonymous = await make_client()
    user = await with_role(make_client, "plain@example.com", UserRole.USER)
    for method, path in routes:
        assert (await anonymous.request(method, path, json={})).status_code == 401, (method, path)
        refused = await user.request(method, path, json={})
        assert refused.status_code == 403, (method, path, refused.text)
        assert refused.json()["error"]["code"] == "FORBIDDEN"


async def test_metrics_and_health(make_client: ClientFactory) -> None:
    admin = await with_role(make_client, "admin@example.com", UserRole.ADMIN)
    data = (await admin.get(f"{A}/metrics/overview")).json()["data"]
    assert data["users_total"] >= 1 and data["currency"] == "INR"
    series = (
        await admin.get(f"{A}/metrics/timeseries", params={"metric": "signups", "days": 14})
    ).json()["data"]
    assert len(series["points"]) == 14 and series["points"][-1]["value"] >= 1
    for metric in ("active_users", "food_logs", "workouts", "scans", "revenue"):
        assert (
            await admin.get(f"{A}/metrics/timeseries", params={"metric": metric})
        ).status_code == 200

    health = (await admin.get(f"{A}/system/health")).json()["data"]
    checks = {c["name"]: c for c in health["checks"]}
    assert checks["Database"]["status"] == "ok" and checks["Migrations"]["status"] == "ok"
    assert checks["File storage"]["status"] == "ok"
    assert "demo mode" in checks["FitCoach AI"]["detail"]
    assert health["status"] == "ok"


async def test_suspending_signs_the_person_out_and_is_audited(make_client: ClientFactory) -> None:
    admin = await with_role(make_client, "admin@example.com", UserRole.ADMIN)
    member = await with_role(make_client, "member@example.com", UserRole.USER)
    found = (await admin.get(f"{A}/users", params={"q": "member@"})).json()["data"]
    assert found["total"] == 1
    member_id = found["items"][0]["id"]
    detail = (await admin.get(f"{A}/users/{member_id}")).json()["data"]
    assert detail["onboarded"] is True and detail["food_logs"] == 0

    suspended = await admin.patch(
        f"{A}/users/{member_id}", json={"status": "suspended", "reason": "spam"}
    )
    assert suspended.status_code == 200 and suspended.json()["data"]["status"] == "suspended"
    assert (await member.get(f"{API}/users/me")).status_code == 401
    fresh = await make_client()
    assert (
        await fresh.post(
            f"{API}/auth/login", json={"email": "member@example.com", "password": PASSWORD}
        )
    ).status_code != 200

    logs = (await admin.get(f"{A}/audit-logs", params={"target_id": member_id})).json()["data"][
        "items"
    ]
    assert logs[0]["action"] == "admin.user_updated"
    assert (
        logs[0]["metadata"]["before"]["status"] == "active"
        and logs[0]["metadata"]["after"]["status"] == "suspended"
    )
    assert logs[0]["actor_email"] == "admin@example.com"

    reactivated = await admin.patch(f"{A}/users/{member_id}", json={"status": "active"})
    assert reactivated.json()["data"]["status"] == "active"
    await login(fresh, "member@example.com")


async def test_role_changes_need_a_super_admin_and_their_password(
    make_client: ClientFactory,
) -> None:
    admin = await with_role(make_client, "admin@example.com", UserRole.ADMIN)
    boss = await with_role(make_client, "boss@example.com", UserRole.SUPER_ADMIN)
    await with_role(make_client, "member@example.com", UserRole.USER)
    member_id = (await admin.get(f"{A}/users", params={"q": "member@"})).json()["data"]["items"][0][
        "id"
    ]
    admin_id = (await admin.get(f"{A}/users", params={"q": "admin@"})).json()["data"]["items"][0][
        "id"
    ]

    refused = await admin.patch(
        f"{A}/users/{member_id}", json={"role": "admin", "current_password": PASSWORD}
    )
    assert refused.status_code == 403
    assert (
        await admin.patch(f"{A}/users/{admin_id}", json={"status": "suspended"})
    ).status_code == 403  # self

    wrong = await boss.patch(
        f"{A}/users/{member_id}", json={"role": "admin", "current_password": "nope"}
    )
    assert wrong.status_code == 403 and wrong.json()["error"]["code"] == "REAUTH_REQUIRED"
    promoted = await boss.patch(
        f"{A}/users/{member_id}", json={"role": "admin", "current_password": PASSWORD}
    )
    assert promoted.status_code == 200 and promoted.json()["data"]["role"] == "admin"
    # An admin can't act on someone of the same rank.
    assert (
        await admin.patch(f"{A}/users/{member_id}", json={"status": "suspended"})
    ).status_code == 403


async def test_food_management_keeps_dataset_nutrients_locked(make_client: ClientFactory) -> None:
    admin = await with_role(make_client, "admin@example.com", UserRole.ADMIN)
    member = await with_role(make_client, "member@example.com", UserRole.USER)
    body: dict[str, Any] = {
        "name": "Coconut chutney",
        "aliases": ["Thengai chutney", "nariyal chutney"],
        "category_slug": None,
        "diet_type": "vegan",
        "calories_per_100": 210,
        "protein_per_100": 3,
        "carbs_per_100": 8,
        "fat_per_100": 19,
        "servings": [{"label": "2 tablespoons", "grams": 30}],
        "source_description": "Test recipe",
    }
    bad = await admin.post(f"{A}/foods", json={**body, "calories_per_100": 900})
    assert bad.status_code == 422 and "don't match" in bad.text
    created = (await admin.post(f"{A}/foods", json=body)).json()["data"]
    assert created["source"] == "admin" and created["nutrients_editable"] is True
    assert created["aliases"] == ["thengai chutney", "nariyal chutney"]
    search = {"q": "thengai chutney"}  # "thengai" alone is also fresh coconut
    found = (await member.get(f"{API}/nutrition/foods", params=search)).json()["data"]["items"]
    assert found and found[0]["name"] == "Coconut chutney"

    idli = (await admin.get(f"{A}/foods", params={"q": "idli", "source": "usda_fndds"})).json()[
        "data"
    ]["items"][0]
    locked = await admin.patch(f"{A}/foods/{idli['id']}", json={"calories_per_100": 50})
    assert locked.status_code == 422 and locked.json()["error"]["code"] == "NUTRIENTS_LOCKED"
    renamed = await admin.patch(
        f"{A}/foods/{idli['id']}", json={"aliases": ["idly", "iddli", "rice cake"]}
    )
    assert "rice cake" in renamed.json()["data"]["aliases"]
    assert created["verified"] is False
    verified = await admin.post(f"{A}/foods/{created['id']}/verify")
    assert verified.json()["data"]["verified"] is True

    off = await admin.patch(f"{A}/foods/{created['id']}", json={"is_active": False})
    assert off.json()["data"]["is_active"] is False
    hidden = (await member.get(f"{API}/nutrition/foods", params=search)).json()["data"]["items"]
    assert "Coconut chutney" not in {f["name"] for f in hidden}
    assert {
        "admin.food_created",
        "admin.food_updated",
        "admin.food_verified",
    } <= await audit_actions(admin)


CSV_HEADER = (
    "ref,name,aliases,category,diet_type,calories,protein_g,carbs_g,fat_g,fiber_g,sugar_g,"
    "sodium_mg,serving_label,serving_grams,source\n"
)


async def test_csv_import_is_all_or_nothing(make_client: ClientFactory) -> None:
    admin = await with_role(make_client, "admin@example.com", UserRole.ADMIN)
    good = (
        "kitchen:1,Pesarattu,moong dosa|green gram dosa,,vegan,170,8,24,5,3,1,300,"
        "1 medium,90,Home recipe\n"
    )
    bad = "kitchen:2,Broken,,,veg,999,1,1,1,,,,,,\nkitchen:1,Duplicate,,,veg,100,5,10,4,,,,,,\n"

    def upload(text: str) -> dict[str, tuple[str, bytes, str]]:
        return {"file": ("foods.csv", (CSV_HEADER + text).encode(), "text/csv")}

    report = (
        await admin.post(f"{A}/foods/import", params={"dry_run": "false"}, files=upload(good + bad))
    ).json()["data"]
    assert report["dry_run"] is True and report["errors"] == 2  # errors force a dry run
    errors = {r["row"]: r["errors"] for r in report["rows"] if r["action"] == "error"}
    assert any("calories" in e for e in errors[3]) and any("more than once" in e for e in errors[4])
    assert not (await admin.get(f"{A}/foods", params={"q": "pesarattu"})).json()["data"]["items"]

    preview = (await admin.post(f"{A}/foods/import", files=upload(good))).json()["data"]
    assert preview["dry_run"] is True and preview["created"] == 1
    done = (
        await admin.post(f"{A}/foods/import", params={"dry_run": "false"}, files=upload(good))
    ).json()["data"]
    assert done["dry_run"] is False and done["created"] == 1
    again = (
        await admin.post(
            f"{A}/foods/import",
            params={"dry_run": "false"},
            files=upload(good.replace("170", "172")),
        )
    ).json()["data"]
    assert again["updated"] == 1 and again["created"] == 0
    food = (await admin.get(f"{A}/foods", params={"q": "pesarattu"})).json()["data"]["items"][0]
    assert food["calories_per_100"] == 172 and food["servings"] == 1

    missing = await admin.post(
        f"{A}/foods/import", files={"file": ("x.csv", b"name,calories\nA,1\n", "text/csv")}
    )
    assert missing.status_code == 400 and "Missing columns" in missing.text


async def test_exercises_meal_plans_and_announcements(make_client: ClientFactory) -> None:
    admin = await with_role(make_client, "admin@example.com", UserRole.ADMIN)
    member = await with_role(make_client, "member@example.com", UserRole.USER)

    created = await admin.post(
        f"{A}/exercises",
        json={
            "name": "Mudgar swing",
            "aliases": ["mace swing"],
            "primary_muscle_slug": "shoulders",
            "equipment": "other",
            "difficulty": "intermediate",
            "mechanic": "compound",
            "tracking_type": "reps",
            "instructions": [
                "Hold the mudgar with both hands",
                "Swing it behind your back in a circle",
            ],
        },
    )
    assert created.status_code == 201, created.text
    exercise = created.json()["data"]
    assert exercise["slug"] == "mudgar-swing"

    async def library_names() -> set[str]:
        page = await member.get(f"{API}/workouts/exercises", params={"q": "mace swing"})
        return {e["name"] for e in page.json()["data"]["items"]}

    assert "Mudgar swing" in await library_names()
    await admin.patch(f"{A}/exercises/{exercise['id']}", json={"is_active": False})
    assert "Mudgar swing" not in await library_names()

    plans = (await admin.get(f"{A}/meal-plans")).json()["data"]
    assert len(plans) == 5 and all("followers" in p for p in plans)
    await admin.patch(f"{A}/meal-plans/vegan-balanced", json={"is_published": False})
    assert "vegan-balanced" not in {
        p["slug"] for p in (await member.get(f"{API}/meal-plans")).json()["data"]
    }
    # Meal plans are shared reference data that outlive the test's users: put it back.
    await admin.patch(f"{A}/meal-plans/vegan-balanced", json={"is_published": True})

    bad = await admin.post(
        f"{A}/announcements",
        json={
            "title": "Hi",
            "body": "Hello",
            "link_href": "javascript:alert(1)",
            "link_label": "x",
        },
    )
    assert bad.status_code == 422
    note = (
        await admin.post(
            f"{A}/announcements",
            json={
                "title": "Navratri recipes",
                "body": "Fasting foods like sabudana and rajgira are now in the food database.",
                "link_href": "/nutrition/add",
                "link_label": "Search foods",
                "is_published": True,
            },
        )
    ).json()["data"]
    shown = (await member.get(f"{API}/announcements")).json()["data"]
    assert [a["title"] for a in shown] == ["Navratri recipes"]
    await admin.put(
        f"{A}/announcements/{note['id']}",
        json={
            **{k: note[k] for k in ("title", "body", "link_href", "link_label")},
            "is_published": False,
        },
    )
    assert (await member.get(f"{API}/announcements")).json()["data"] == []
    assert (await admin.delete(f"{A}/announcements/{note['id']}")).status_code == 200

    assert {
        "admin.exercise_created",
        "admin.exercise_updated",
        "admin.meal_plan_updated",
        "admin.announcement_created",
        "admin.announcement_updated",
        "admin.announcement_deleted",
    } <= await audit_actions(admin)


@pytest.mark.parametrize("path", ["payments", "subscriptions", "payment-events", "audit-logs"])
async def test_billing_and_audit_views(make_client: ClientFactory, path: str) -> None:
    admin = await with_role(make_client, "admin@example.com", UserRole.ADMIN)
    page = (await admin.get(f"{A}/{path}")).json()["data"]
    assert set(page) == {"items", "total"}
