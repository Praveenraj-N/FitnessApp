import hashlib
import io
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from PIL import Image

from app.ai import food_scan_service
from app.ai.common import ProviderError
from app.ai.food_classification.matcher import match_label
from app.ai.food_detection.base import DetectedFood, RecognitionHints, RecognitionResult
from app.ai.food_detection.mock import PLATES
from app.core.config import get_settings
from app.database.session import SessionFactory
from app.integrations.storage.service import get_storage
from app.jobs.queue import get_job_queue
from app.repositories import users
from tests.conftest import API, PROFILE, ClientFactory, make_premium, signed_in

S = f"{API}/nutrition/scans"


def today() -> str:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()


def photo(shade: int) -> bytes:
    """Different shades give different bytes, so the mock picks different plates."""
    out = io.BytesIO()
    Image.new("RGB", (640, 480), (shade, 120, 60)).save(out, format="JPEG")
    return out.getvalue()


def photo_for_plate(index: int) -> bytes:
    for shade in range(256):
        data = photo(shade)
        if hashlib.sha256(data).digest()[0] % len(PLATES) == index:
            return data
    raise AssertionError("no shade maps to that plate")


async def member(make_client: ClientFactory, email: str = "scanner@example.com") -> AsyncClient:
    client = await signed_in(make_client, email)
    await make_premium(email)
    assert (await client.put(f"{API}/users/me/profile", json=PROFILE)).status_code == 200
    return client


async def scan(client: AsyncClient, data: bytes) -> dict:  # type: ignore[type-arg]
    response = await client.post(S, files={"file": ("meal.jpg", data, "image/jpeg")})
    assert response.status_code == 202, response.text
    assert response.json()["data"]["status"] == "pending"
    await get_job_queue().drain()
    result = (await client.get(f"{S}/{response.json()['data']['id']}")).json()["data"]
    return result  # type: ignore[no-any-return]


async def test_scan_review_and_confirm_to_diary(make_client: ClientFactory) -> None:
    client = await member(make_client)
    result = await scan(client, photo_for_plate(0))  # idli, sambar, coconut chutney

    assert result["status"] == "completed" and result["is_demo"] is True
    assert "estimates" in result["disclaimer"]
    by_label = {i["detected_label"]: i for i in result["items"]}
    assert by_label["idli"]["food"]["name"] == "Idli"
    assert by_label["sambar"]["food"]["name"] == "Sambar"
    # Not in the database: shown as unmatched, never given invented nutrition.
    chutney = by_label["coconut chutney"]
    assert chutney["food"] is None and chutney["calories"] is None
    assert result["unresolved_count"] == 1

    # Nutrition comes from the food database for the grams on screen.
    idli = by_label["idli"]
    assert idli["grams"] == 120
    per_100 = idli["food"]["calories_per_100"]
    assert idli["calories"] == pytest.approx(per_100 * 1.2, abs=0.1)

    blocked = await client.post(
        f"{S}/{result['id']}/confirm", json={"meal_type": "breakfast", "log_date": today()}
    )
    assert blocked.status_code == 422 and blocked.json()["error"]["code"] == "SCAN_UNRESOLVED"

    # Fix it up: more idli, drop the chutney, add curd.
    edited = await client.patch(f"{S}/{result['id']}/items/{idli['id']}", json={"grams": 160})
    assert edited.json()["data"]["items"][0]["calories"] == pytest.approx(per_100 * 1.6, abs=0.1)
    await client.delete(f"{S}/{result['id']}/items/{chutney['id']}")
    curd = (await client.get(f"{API}/nutrition/foods", params={"q": "curd"})).json()["data"][
        "items"
    ][0]
    added = await client.post(
        f"{S}/{result['id']}/items", json={"food_id": curd["id"], "grams": 100}
    )
    assert added.json()["data"]["unresolved_count"] == 0

    confirmed = await client.post(
        f"{S}/{result['id']}/confirm", json={"meal_type": "breakfast", "log_date": today()}
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["data"]["status"] == "confirmed"

    diary = (await client.get(f"{API}/nutrition/diary", params={"date": today()})).json()["data"]
    breakfast = next(m for m in diary["meals"] if m["meal_type"] == "breakfast")
    assert {e["food_name"] for e in breakfast["entries"]} == {"Idli", "Sambar", curd["name"]}
    assert all(e["source"] == "scan" for e in breakfast["entries"])
    sambar_entry = next(e for e in breakfast["entries"] if e["food_name"] == "Sambar")
    assert (
        sambar_entry["serving_label"] == "1 katori"
    )  # untouched portion keeps its household label

    again = await client.patch(f"{S}/{result['id']}/items/{idli['id']}", json={"grams": 10})
    assert again.status_code == 409


async def test_scans_are_private_and_discard_deletes_the_image(make_client: ClientFactory) -> None:
    owner = await member(make_client)
    result = await scan(owner, photo(10))
    image = await owner.get(result["image_url"])
    assert image.status_code == 200 and image.headers["content-type"] == "image/jpeg"

    stranger = await member(make_client, "stranger@example.com")
    assert (await stranger.get(f"{S}/{result['id']}")).status_code == 404
    assert (await stranger.get(result["image_url"])).status_code == 404
    assert (await stranger.delete(f"{S}/{result['id']}")).status_code == 404

    assert (await owner.delete(f"{S}/{result['id']}")).status_code == 200
    assert (await owner.get(f"{S}/{result['id']}")).status_code == 404
    assert (await owner.get(result["image_url"])).status_code == 404


async def test_scan_needs_verified_email_and_a_real_image(make_client: ClientFactory) -> None:
    unverified = await signed_in(make_client, "new@example.com", verify=False)
    response = await unverified.post(S, files={"file": ("m.jpg", photo(1), "image/jpeg")})
    assert response.status_code == 403 and response.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"

    client = await member(make_client)
    fake = await client.post(S, files={"file": ("m.jpg", b"<svg/>", "image/jpeg")})
    assert fake.status_code == 400 and fake.json()["error"]["code"] == "INVALID_FILE"


async def test_daily_quota(make_client: ClientFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_scan_daily_limit", 2)
    client = await member(make_client)
    for shade in (1, 2):
        await scan(client, photo(shade))
    status = (await client.get(f"{API}/ai/status")).json()["data"]
    assert next(q for q in status["quotas"] if q["feature"] == "food_scan")["remaining"] == 0
    third = await client.post(S, files={"file": ("m.jpg", photo(3), "image/jpeg")})
    assert third.status_code == 429 and third.json()["error"]["code"] == "QUOTA_EXCEEDED"


class _Fake:
    name = "fake"
    model = "fake-1"

    def __init__(self, result: RecognitionResult | Exception) -> None:
        self._result = result

    async def recognize(self, image: bytes, *, hints: RecognitionHints) -> RecognitionResult:
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


@pytest.mark.parametrize(
    ("outcome", "code"),
    [
        (
            RecognitionResult(provider="fake", model="fake-1", is_food_image=False, items=[]),
            "NOT_FOOD",
        ),
        (ProviderError("PROVIDER_UNAVAILABLE", "down"), "PROVIDER_UNAVAILABLE"),
        (RuntimeError("boom"), "INTERNAL_ERROR"),
    ],
)
async def test_failed_scans_explain_themselves(
    make_client: ClientFactory,
    monkeypatch: pytest.MonkeyPatch,
    outcome: RecognitionResult | Exception,
    code: str,
) -> None:
    monkeypatch.setattr(food_scan_service, "get_vision_provider", lambda: _Fake(outcome))
    client = await member(make_client)
    result = await scan(client, photo(5))
    assert result["status"] == "failed" and result["error_code"] == code
    assert result["error_message"]  # a sentence for the user, not a stack trace


async def test_model_grams_are_clamped(
    make_client: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    huge = RecognitionResult(
        provider="fake",
        model="fake-1",
        is_food_image=True,
        items=[DetectedFood(label="idli", confidence=0.3, estimated_grams=9000)],
    )
    monkeypatch.setattr(food_scan_service, "get_vision_provider", lambda: _Fake(huge))
    client = await member(make_client)
    item = (await scan(client, photo(6)))["items"][0]
    assert item["grams"] == 1500 and item["low_confidence"] is True


async def test_matcher_handles_aliases_typos_and_unknowns(make_client: ClientFactory) -> None:
    await member(make_client)
    async with SessionFactory() as db:
        user = await users.get_by_email(db, "scanner@example.com")
        assert user is not None
        assert (await match_label(db, user.id, "Dal Tadka")).food.name == "Dal"  # type: ignore[union-attr]
        assert (await match_label(db, user.id, "chiken biryani")).food.name == "Chicken biryani"  # type: ignore[union-attr]
        unknown = await match_label(db, user.id, "coconut chutney")
        assert unknown.food is None


async def test_purge_removes_old_unconfirmed_scans(make_client: ClientFactory) -> None:
    client = await member(make_client)
    result = await scan(client, photo(7))
    async with SessionFactory() as db:
        assert await food_scan_service.purge_old(db, get_storage(), days=0) >= 1
    assert (await client.get(f"{S}/{result['id']}")).status_code == 404
