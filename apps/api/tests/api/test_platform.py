from httpx import AsyncClient

from tests.conftest import API


async def test_health(client: AsyncClient) -> None:
    assert (await client.get(f"{API}/health/live")).json()["data"]["status"] == "ok"
    ready = await client.get(f"{API}/health/ready")
    assert ready.status_code == 200
    assert ready.json()["data"]["database"] == "ok"


async def test_security_headers_and_request_id(client: AsyncClient) -> None:
    response = await client.get(f"{API}/health/live")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert len(response.headers["X-Request-ID"]) == 36


async def test_unknown_route_uses_error_envelope(client: AsyncClient) -> None:
    response = await client.get(f"{API}/does-not-exist")
    assert response.status_code == 404
    assert response.json()["success"] is False
    assert response.json()["error"]["code"] == "NOT_FOUND"


async def test_public_tools(client: AsyncClient) -> None:
    bmi = await client.post(f"{API}/tools/bmi", json={"weight_kg": 70, "height_cm": 175})
    assert bmi.json()["data"]["bmi"] == 22.9

    bmr = await client.post(
        f"{API}/tools/bmr",
        json={"weight_kg": 70, "height_cm": 175, "age": 30, "sex_for_calculation": "male"},
    )
    assert bmr.json()["data"]["bmr"] == 1649

    tdee = await client.post(
        f"{API}/tools/tdee",
        json={
            "weight_kg": 70,
            "height_cm": 175,
            "age": 30,
            "sex_for_calculation": "male",
            "activity_level": "moderate",
            "fitness_goal": "weight_loss",
        },
    )
    data = tdee.json()["data"]
    assert (data["bmr"], data["tdee"]) == (1649, 2556)
    assert data["suggested_targets"]["calories"] == 2045

    both_ages = await client.post(
        f"{API}/tools/bmr",
        json={
            "weight_kg": 70,
            "height_cm": 175,
            "age": 30,
            "date_of_birth": "1996-01-01",
            "sex_for_calculation": "male",
        },
    )
    assert both_ages.status_code == 422


async def test_openapi_is_served_outside_production(client: AsyncClient) -> None:
    response = await client.get(f"{API}/openapi.json")
    assert response.status_code == 200
    assert f"{API}/auth/login" in response.json()["paths"]
