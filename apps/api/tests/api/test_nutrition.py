from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient

from tests.conftest import API, PROFILE, ClientFactory, make_premium, signed_in

N = f"{API}/nutrition"


def today_ist() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


async def onboarded(make_client: ClientFactory, email: str = "eater@example.com") -> AsyncClient:
    client = await signed_in(make_client, email)
    assert (await client.put(f"{API}/users/me/profile", json=PROFILE)).status_code == 200
    assert (
        await client.post(f"{API}/users/me/goals", json={"source": "calculated"})
    ).status_code == 201
    return client


async def find(client: AsyncClient, q: str) -> dict[str, Any]:
    response = await client.get(f"{N}/foods", params={"q": q})
    assert response.status_code == 200, response.text
    items = response.json()["data"]["items"]
    assert items, f"no results for {q!r}"
    return items[0]


def serving(food: dict[str, Any], label: str) -> dict[str, Any]:
    return next(s for s in food["servings"] if s["label"] == label)


async def log(client: AsyncClient, **body: Any) -> dict[str, Any]:
    body.setdefault("meal_type", "breakfast")
    body.setdefault("log_date", today_ist().isoformat())
    response = await client.post(f"{N}/logs", json=body)
    assert response.status_code == 201, response.text
    return response.json()["data"]


# --- Search -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("idli", "Idli"),
        ("idly", "Idli"),  # alias
        ("chapathi", "Chapati"),  # regional spelling
        ("biryni", "Chicken biryani"),  # typo
        ("dahi", "Curd (plain yogurt)"),
        ("bhindi", "Okra, cooked"),
        ("toor", "Toor dal (pigeon peas), cooked"),
        ("urad dal", "Urad (black gram), cooked"),
        ("karela", "Bitter gourd, cooked"),
        ("lauki", "Bottle gourd, cooked"),
        ("sabudana", "Sabudana (tapioca pearls), dry"),
        ("besan", "Besan (chickpea flour)"),
        ("chikoo", "Chikoo (sapodilla)"),
        ("jamun", "Jamun (java plum)"),
        ("arbi", "Taro root, cooked"),
        ("vazhakkai", "Raw banana (plantain), boiled"),
    ],
)
async def test_search_matches_names_aliases_and_typos(
    make_client: ClientFactory, query: str, expected: str
) -> None:
    client = await onboarded(make_client)
    response = await client.get(f"{N}/foods", params={"q": query})
    names = [f["name"] for f in response.json()["data"]["items"]]
    assert expected in names[:3], names


async def test_search_filters_by_diet_and_category(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    veg = await client.get(f"{N}/foods", params={"q": "biryani", "diet": "vegetarian"})
    names = [f["name"] for f in veg.json()["data"]["items"]]
    assert "Vegetable biryani" in names
    assert "Chicken biryani" not in names

    fruits = await client.get(f"{N}/foods", params={"category": "fruits", "limit": 50})
    data = fruits.json()["data"]
    assert data["total"] >= 10
    assert all(f["category"]["slug"] == "fruits" for f in data["items"])


async def test_search_results_include_servings_and_source(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    idli = await find(client, "idli")
    assert idli["calories_per_100"] == 128
    assert serving(idli, "1 piece")["grams"] == 38
    assert serving(idli, "1 piece")["is_default"] is True
    assert "FNDDS" in idli["source_description"]
    assert idli["verified"] is True


async def test_search_requires_auth(client: AsyncClient) -> None:
    assert (await client.get(f"{N}/foods", params={"q": "idli"})).status_code == 401


# --- Logging and the diary --------------------------------------------------------------------


async def test_log_food_by_serving_and_grams(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    idli = await find(client, "idli")
    entry = await log(
        client, food_id=idli["id"], serving_id=serving(idli, "1 piece")["id"], quantity=3
    )
    assert entry["amount_g"] == 114
    assert entry["serving_label"] == "1 piece"
    assert entry["calories"] == pytest.approx(145.9)  # 128 kcal/100 g x 114 g

    sambar = await find(client, "sambar")
    by_grams = await log(client, food_id=sambar["id"], quantity=150)
    assert by_grams["serving_label"] is None
    assert by_grams["amount_g"] == 150


async def test_diary_groups_meals_and_totals_against_targets(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    idli = await find(client, "idli")
    rice = await find(client, "chawal")
    a = await log(client, food_id=idli["id"], serving_id=serving(idli, "1 piece")["id"], quantity=2)
    b = await log(client, food_id=rice["id"], quantity=200, meal_type="lunch")

    response = await client.get(f"{N}/diary", params={"date": today_ist().isoformat()})
    diary = response.json()["data"]
    assert [m["meal_type"] for m in diary["meals"]] == ["breakfast", "lunch", "dinner", "snack"]
    assert [e["id"] for e in diary["meals"][0]["entries"]] == [a["id"]]
    assert [e["id"] for e in diary["meals"][1]["entries"]] == [b["id"]]
    assert diary["meals"][2]["entries"] == []
    assert diary["totals"]["calories"] == pytest.approx(a["calories"] + b["calories"], abs=0.1)
    assert diary["targets"]["calories"] > 0
    assert diary["logging_streak"] == 1


async def test_edit_and_delete_entry(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    dosa = await find(client, "dosa")
    entry = await log(
        client, food_id=dosa["id"], serving_id=serving(dosa, "1 medium")["id"], quantity=1
    )

    bigger = await client.patch(
        f"{N}/logs/{entry['id']}",
        json={"serving_id": serving(dosa, "1 large")["id"], "meal_type": "dinner"},
    )
    assert bigger.status_code == 200
    assert bigger.json()["data"]["amount_g"] == 155
    assert bigger.json()["data"]["meal_type"] == "dinner"

    grams = await client.patch(f"{N}/logs/{entry['id']}", json={"serving_id": None})
    assert grams.json()["data"]["serving_label"] is None
    assert grams.json()["data"]["quantity"] == 155  # same amount, now in grams

    assert (await client.delete(f"{N}/logs/{entry['id']}")).status_code == 200
    diary = (await client.get(f"{N}/diary", params={"date": today_ist().isoformat()})).json()[
        "data"
    ]
    assert diary["totals"]["calories"] == 0


async def test_rejects_invalid_entries(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    idli = await find(client, "idli")
    dosa = await find(client, "dosa")
    wrong_serving = await client.post(
        f"{N}/logs",
        json={
            "food_id": idli["id"],
            "serving_id": serving(dosa, "1 medium")["id"],
            "quantity": 1,
            "meal_type": "breakfast",
            "log_date": today_ist().isoformat(),
        },
    )
    assert wrong_serving.status_code == 422
    assert wrong_serving.json()["error"]["code"] == "INVALID_FOOD_ENTRY"

    too_many = await client.post(
        f"{N}/logs",
        json={
            "food_id": idli["id"],
            "serving_id": serving(idli, "1 piece")["id"],
            "quantity": 51,
            "meal_type": "breakfast",
            "log_date": today_ist().isoformat(),
        },
    )
    assert too_many.status_code == 422

    far_future = await client.post(
        f"{N}/logs",
        json={
            "food_id": idli["id"],
            "quantity": 100,
            "meal_type": "breakfast",
            "log_date": (today_ist() + timedelta(days=30)).isoformat(),
        },
    )
    assert far_future.json()["error"]["code"] == "INVALID_DATE"


async def test_quick_add(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    response = await client.post(
        f"{N}/logs/quick-add",
        json={
            "name": "Wedding buffet",
            "calories": 900,
            "protein_g": 25,
            "meal_type": "dinner",
            "log_date": today_ist().isoformat(),
        },
    )
    assert response.status_code == 201
    entry = response.json()["data"]
    assert (entry["food_id"], entry["source"], entry["calories"]) == (None, "quick_add", 900)
    change = await client.patch(f"{N}/logs/{entry['id']}", json={"quantity": 2})
    assert change.status_code == 422


async def test_copy_yesterdays_breakfast(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    yesterday = today_ist() - timedelta(days=1)
    idli = await find(client, "idli")
    await log(
        client,
        food_id=idli["id"],
        serving_id=serving(idli, "1 piece")["id"],
        quantity=3,
        log_date=yesterday.isoformat(),
    )
    await log(
        client, food_id=idli["id"], quantity=100, log_date=yesterday.isoformat(), meal_type="dinner"
    )

    copied = await client.post(
        f"{N}/logs/copy",
        json={
            "from_date": yesterday.isoformat(),
            "to_date": today_ist().isoformat(),
            "meal_type": "breakfast",
        },
    )
    assert copied.status_code == 201
    assert len(copied.json()["data"]) == 1
    assert copied.json()["data"][0]["source"] == "copy"

    nothing = await client.post(
        f"{N}/logs/copy",
        json={
            "from_date": yesterday.isoformat(),
            "to_date": today_ist().isoformat(),
            "meal_type": "lunch",
        },
    )
    assert nothing.status_code == 404


async def test_logging_streak_counts_consecutive_days(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    rice = await find(client, "rice")
    for days_ago in (1, 2, 3, 5):
        await log(
            client,
            food_id=rice["id"],
            quantity=100,
            log_date=(today_ist() - timedelta(days=days_ago)).isoformat(),
        )
    diary = (await client.get(f"{N}/diary", params={"date": today_ist().isoformat()})).json()[
        "data"
    ]
    assert diary["logging_streak"] == 3  # today not logged yet: yesterday, 2 and 3 days ago


async def test_entries_are_private(make_client: ClientFactory) -> None:
    alice = await onboarded(make_client, "alice@example.com")
    idli = await find(alice, "idli")
    entry = await log(alice, food_id=idli["id"], quantity=100)

    bob = await onboarded(make_client, "bob@example.com")
    assert (await bob.patch(f"{N}/logs/{entry['id']}", json={"quantity": 1})).status_code == 404
    assert (await bob.delete(f"{N}/logs/{entry['id']}")).status_code == 404
    diary = (await bob.get(f"{N}/diary", params={"date": today_ist().isoformat()})).json()["data"]
    assert diary["totals"]["calories"] == 0


async def test_snapshot_survives_food_changes(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    custom = (
        await client.post(
            f"{N}/foods",
            json={
                "name": "Amma's rasam",
                "serving_label": "1 cup",
                "serving_grams": 200,
                "calories": 60,
                "protein_g": 2,
                "carbs_g": 9,
                "fat_g": 2,
            },
        )
    ).json()["data"]
    entry = await log(
        client, food_id=custom["id"], serving_id=custom["servings"][0]["id"], quantity=1
    )
    assert (await client.delete(f"{N}/foods/{custom['id']}")).status_code == 200
    diary = (await client.get(f"{N}/diary", params={"date": today_ist().isoformat()})).json()[
        "data"
    ]
    kept = diary["meals"][0]["entries"][0]
    assert (kept["id"], kept["food_name"], kept["calories"]) == (entry["id"], "Amma's rasam", 60)


# --- Custom foods, favourites, recents ----------------------------------------------------------


async def test_custom_foods_are_private_and_stored_per_100g(make_client: ClientFactory) -> None:
    alice = await onboarded(make_client, "alice@example.com")
    created = await alice.post(
        f"{N}/foods",
        json={
            "name": "Protein bar",
            "serving_label": "1 bar",
            "serving_grams": 60,
            "calories": 240,
            "protein_g": 20,
            "carbs_g": 22,
            "fat_g": 8,
            "diet_type": "veg",
        },
    )
    assert created.status_code == 201
    food = created.json()["data"]
    assert (food["calories_per_100"], food["protein_per_100"]) == (400, pytest.approx(33.33))
    assert food["is_custom"] is True and food["verified"] is False

    assert (await find(alice, "protein bar"))["id"] == food["id"]
    bob = await onboarded(make_client, "bob@example.com")
    results = (await bob.get(f"{N}/foods", params={"q": "protein bar"})).json()["data"]["items"]
    assert food["id"] not in [f["id"] for f in results]
    assert (await bob.get(f"{N}/foods/{food['id']}")).status_code == 404
    assert (await bob.delete(f"{N}/foods/{food['id']}")).status_code == 404


async def test_global_foods_cannot_be_deleted(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    idli = await find(client, "idli")
    assert (await client.delete(f"{N}/foods/{idli['id']}")).status_code == 404


async def test_favourites(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    idli = await find(client, "idli")
    assert (await client.put(f"{N}/foods/{idli['id']}/favorite")).status_code == 200
    assert (await client.put(f"{N}/foods/{idli['id']}/favorite")).status_code == 200  # idempotent
    favs = (await client.get(f"{N}/foods/favorites")).json()["data"]
    assert [f["id"] for f in favs] == [idli["id"]]
    assert (await find(client, "idli"))["is_favorite"] is True
    await client.delete(f"{N}/foods/{idli['id']}/favorite")
    assert (await client.get(f"{N}/foods/favorites")).json()["data"] == []


async def test_recent_and_frequent_remember_last_portion(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    idli = await find(client, "idli")
    dosa = await find(client, "dosa")
    piece = serving(idli, "1 piece")["id"]
    await log(client, food_id=idli["id"], serving_id=piece, quantity=2)
    await log(client, food_id=idli["id"], serving_id=piece, quantity=4)
    await log(client, food_id=dosa["id"], quantity=80, meal_type="dinner")

    recent = (await client.get(f"{N}/foods/recent")).json()["data"]
    assert [r["food"]["name"] for r in recent] == ["Plain dosa", "Idli"]
    idli_recent = recent[1]
    assert (idli_recent["serving_id"], idli_recent["quantity"], idli_recent["times_logged"]) == (
        piece,
        4,
        2,
    )

    frequent = (await client.get(f"{N}/foods/frequent")).json()["data"]
    assert frequent[0]["food"]["name"] == "Idli"


# --- Saved meals ------------------------------------------------------------------------------


async def test_saved_meal_from_diary_and_log_it(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    rice = await find(client, "chawal")
    dal = await find(client, "dal")
    yesterday = (today_ist() - timedelta(days=1)).isoformat()
    await log(client, food_id=rice["id"], quantity=200, meal_type="lunch", log_date=yesterday)
    await log(
        client,
        food_id=dal["id"],
        serving_id=serving(dal, "1 cup")["id"],
        quantity=1,
        meal_type="lunch",
        log_date=yesterday,
    )

    saved = await client.post(
        f"{N}/saved-meals/from-diary",
        json={"name": "Rice and dal", "log_date": yesterday, "meal_type": "lunch"},
    )
    assert saved.status_code == 201, saved.text
    meal = saved.json()["data"]
    assert [i["food_name"] for i in meal["items"]] == ["Rice, white, cooked", "Dal"]
    assert meal["default_meal_type"] == "lunch"

    logged = await client.post(
        f"{N}/saved-meals/{meal['id']}/log",
        json={"meal_type": "dinner", "log_date": today_ist().isoformat()},
    )
    assert logged.status_code == 201
    assert {e["source"] for e in logged.json()["data"]} == {"saved_meal"}
    diary = (await client.get(f"{N}/diary", params={"date": today_ist().isoformat()})).json()[
        "data"
    ]
    assert diary["meals"][2]["totals"]["calories"] == pytest.approx(
        meal["totals"]["calories"], abs=0.2
    )

    assert len((await client.get(f"{N}/saved-meals")).json()["data"]) == 1
    other = await onboarded(make_client, "other@example.com")
    assert (
        await other.post(
            f"{N}/saved-meals/{meal['id']}/log",
            json={"meal_type": "lunch", "log_date": today_ist().isoformat()},
        )
    ).status_code == 404
    assert (await client.delete(f"{N}/saved-meals/{meal['id']}")).status_code == 200


# --- Analytics --------------------------------------------------------------------------------


async def test_analytics(make_client: ClientFactory) -> None:
    client = await onboarded(make_client)
    # Ranges past 14 days are Premium (tested in test_billing); this covers the maths.
    await make_premium((await client.get(f"{API}/users/me")).json()["data"]["user"]["email"])
    rice = await find(client, "chawal")
    for days_ago in (0, 2):
        await log(
            client,
            food_id=rice["id"],
            quantity=300,
            log_date=(today_ist() - timedelta(days=days_ago)).isoformat(),
        )
    start = today_ist() - timedelta(days=6)
    data = (
        await client.get(
            f"{N}/analytics", params={"start": start.isoformat(), "end": today_ist().isoformat()}
        )
    ).json()["data"]
    assert len(data["days"]) == 7
    assert data["days_logged"] == 2
    assert data["average"]["calories"] == pytest.approx(data["days"][-1]["calories"])
    assert sum(data["macro_split"].values()) == pytest.approx(100, abs=0.2)
    assert data["days"][-1]["target_calories"] > 0

    too_long = await client.get(
        f"{N}/analytics", params={"start": "2026-01-01", "end": "2026-06-01"}
    )
    assert too_long.status_code == 422
