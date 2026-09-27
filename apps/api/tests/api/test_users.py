from datetime import date

from httpx import AsyncClient
from sqlalchemy import func, select

from app.database.session import SessionFactory
from app.models.goal import Goal
from tests.conftest import API, PROFILE, ClientFactory, login, signed_in


def _years_ago(years: int) -> str:
    today = date.today()
    return today.replace(year=today.year - years).isoformat()


async def test_me_requires_authentication(client: AsyncClient) -> None:
    response = await client.get(f"{API}/users/me")
    assert response.status_code == 401
    body = response.json()
    assert body == {
        "success": False,
        "error": {
            "code": "UNAUTHENTICATED",
            "message": "Authentication required.",
            "request_id": response.headers["X-Request-ID"],
        },
    }


async def test_onboarding_profile_metrics_goal(make_client: ClientFactory) -> None:
    client = await signed_in(make_client)

    me = (await client.get(f"{API}/users/me")).json()["data"]
    assert me["profile"] is None and me["current_goal"] is None
    assert me["onboarding_complete"] is False

    no_profile = await client.get(f"{API}/users/me/metrics")
    assert no_profile.status_code == 409
    assert no_profile.json()["error"]["code"] == "PROFILE_REQUIRED"

    profile = await client.put(f"{API}/users/me/profile", json=PROFILE)
    assert profile.status_code == 200, profile.text
    assert profile.json()["data"]["allergies"] == ["peanuts"]

    metrics = (await client.get(f"{API}/users/me/metrics")).json()["data"]
    assert metrics["bmi"]["category"] == "normal"
    assert metrics["bmr"]["precise"] is True
    assert metrics["tdee"]["activity_factor"] == 1.55
    assert metrics["suggested_targets"]["calories"] < metrics["tdee"]["tdee"]  # weight loss
    assert "estimates" in metrics["disclaimer"]

    goal = await client.post(f"{API}/users/me/goals", json={"source": "calculated"})
    assert goal.status_code == 201, goal.text
    goal_data = goal.json()["data"]["goal"]
    assert goal_data["target_calories"] == metrics["suggested_targets"]["calories"]
    assert goal_data["goal_type"] == "weight_loss"

    me = (await client.get(f"{API}/users/me")).json()["data"]
    assert me["onboarding_complete"] is True
    assert me["current_goal"]["id"] == goal_data["id"]


async def test_profile_validation(make_client: ClientFactory) -> None:
    client = await signed_in(make_client)
    cases = [
        {**PROFILE, "date_of_birth": _years_ago(16)},
        {**PROFILE, "timezone": "Mars/Olympus"},
        {**PROFILE, "height_cm": 20},
        {**PROFILE, "activity_level": "couch"},
    ]
    for payload in cases:
        response = await client.put(f"{API}/users/me/profile", json=payload)
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_profile_rounds_imperial_conversions(make_client: ClientFactory) -> None:
    client = await signed_in(make_client)
    response = await client.put(
        f"{API}/users/me/profile", json={**PROFILE, "weight_kg": 70.30665, "height_cm": 175.26}
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert (data["weight_kg"], data["height_cm"]) == ("70.3", "175.3")


async def test_manual_goal_warns_below_safe_floor(make_client: ClientFactory) -> None:
    client = await signed_in(make_client)
    await client.put(f"{API}/users/me/profile", json=PROFILE)
    response = await client.post(
        f"{API}/users/me/goals", json={"source": "manual", "target_calories": 1100}
    )
    assert response.status_code == 201
    result = response.json()["data"]
    assert result["warnings"]
    assert result["goal"]["source"] == "manual"
    assert float(result["goal"]["protein_g"]) == 126  # defaults from 1.8 g/kg

    missing = await client.post(f"{API}/users/me/goals", json={"source": "manual"})
    assert missing.status_code == 422


async def test_goal_for_same_day_is_replaced(make_client: ClientFactory) -> None:
    client = await signed_in(make_client)
    await client.put(f"{API}/users/me/profile", json=PROFILE)
    await client.post(f"{API}/users/me/goals", json={"source": "calculated"})
    await client.post(
        f"{API}/users/me/goals",
        json={"source": "manual", "target_calories": 2300, "protein_g": 150},
    )
    history = (await client.get(f"{API}/users/me/goals")).json()["data"]
    assert len(history) == 1
    assert history[0]["target_calories"] == 2300
    assert float(history[0]["protein_g"]) == 150


async def test_update_name_and_phone(make_client: ClientFactory) -> None:
    alice = await signed_in(make_client, "alice@example.com")
    response = await alice.patch(
        f"{API}/users/me", json={"name": "  Alice  ", "phone": "+91 98765 43210"}
    )
    assert response.status_code == 200
    assert response.json()["data"]["name"] == "Alice"
    assert response.json()["data"]["phone"] == "+919876543210"

    bob = await signed_in(make_client, "bob@example.com")
    taken = await bob.patch(f"{API}/users/me", json={"phone": "+919876543210"})
    assert taken.status_code == 409
    invalid = await bob.patch(f"{API}/users/me", json={"phone": "12345"})
    assert invalid.status_code == 422


async def test_list_and_revoke_other_device(make_client: ClientFactory) -> None:
    phone = await signed_in(make_client, "devices@example.com")
    laptop = await make_client()
    await login(laptop, "devices@example.com")

    sessions = (await phone.get(f"{API}/users/me/sessions")).json()["data"]
    assert len(sessions) == 2
    other = next(s for s in sessions if not s["current"])

    revoked = await phone.delete(f"{API}/users/me/sessions/{other['id']}")
    assert revoked.status_code == 200
    assert (await laptop.get(f"{API}/users/me")).status_code == 401
    assert (await phone.get(f"{API}/users/me")).status_code == 200


async def test_cannot_revoke_another_users_session(make_client: ClientFactory) -> None:
    victim = await signed_in(make_client, "victim@example.com")
    victim_session = (await victim.get(f"{API}/users/me/sessions")).json()["data"][0]["id"]
    attacker = await signed_in(make_client, "attacker@example.com")
    response = await attacker.delete(f"{API}/users/me/sessions/{victim_session}")
    assert response.status_code == 404
    assert (await victim.get(f"{API}/users/me")).status_code == 200


async def test_goals_are_isolated_per_user(make_client: ClientFactory) -> None:
    alice = await signed_in(make_client, "alice@example.com")
    await alice.put(f"{API}/users/me/profile", json=PROFILE)
    await alice.post(f"{API}/users/me/goals", json={"source": "calculated"})
    bob = await signed_in(make_client, "bob@example.com")
    assert (await bob.get(f"{API}/users/me/goals")).json()["data"] == []
    async with SessionFactory() as db:
        assert await db.scalar(select(func.count()).select_from(Goal)) == 1
