import json
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.ai.coach import agent, tools
from app.ai.coach.llm import LLMEvent, Message, TextDelta, ToolSpec, TurnResult
from app.ai.coach.mock_llm import MockLLMProvider
from app.ai.common import ProviderError
from app.api.v1.routes import ai as ai_routes
from app.core.config import get_settings
from app.database.session import SessionFactory
from app.models.ai import AIMessage
from app.repositories import users
from tests.conftest import API, PROFILE, ClientFactory, make_premium, signed_in

C = f"{API}/ai/conversations"


def today() -> str:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()


def parse_sse(body: str) -> list[dict[str, Any]]:
    events = []
    for chunk in body.strip().split("\n\n"):
        data = next(line[6:] for line in chunk.splitlines() if line.startswith("data: "))
        events.append(json.loads(data))
    return events


async def member(make_client: ClientFactory, email: str = "coachee@example.com") -> AsyncClient:
    client = await signed_in(make_client, email)
    await make_premium(email)
    assert (await client.put(f"{API}/users/me/profile", json=PROFILE)).status_code == 200
    assert (
        await client.post(f"{API}/users/me/goals", json={"source": "calculated"})
    ).status_code == 201
    return client


async def ask(client: AsyncClient, conversation_id: str, text: str) -> list[dict[str, Any]]:
    response = await client.post(f"{C}/{conversation_id}/messages", json={"text": text})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    return parse_sse(response.text)


async def new_conversation(client: AsyncClient) -> str:
    response = await client.post(C)
    assert response.status_code == 201, response.text
    return str(response.json()["data"]["id"])


async def log_food(client: AsyncClient, query: str, grams: int) -> None:
    food = (await client.get(f"{API}/nutrition/foods", params={"q": query})).json()["data"][
        "items"
    ][0]
    response = await client.post(
        f"{API}/nutrition/logs",
        json={"food_id": food["id"], "quantity": grams, "meal_type": "lunch", "log_date": today()},
    )
    assert response.status_code == 201, response.text


async def stored(conversation_id: str) -> list[AIMessage]:
    async with SessionFactory() as db:
        rows = await db.execute(
            select(AIMessage)
            .where(AIMessage.conversation_id == conversation_id)
            .order_by(AIMessage.created_at)
        )
        return list(rows.scalars())


async def test_answer_streams_from_the_users_own_data(make_client: ClientFactory) -> None:
    client = await member(make_client)
    await log_food(client, "paneer", 200)
    cid = await new_conversation(client)

    events = await ask(client, cid, "How much protein am I eating?")
    kinds = [e["type"] for e in events]
    assert kinds[0] == "tool" and events[0]["label"] == "your food log"
    assert "delta" in kinds and kinds[-1] == "done"
    done = events[-1]["message"]
    assert done["tools_used"] == ["your food log"]
    assert "Demo mode" in done["text"]
    assert done["text"] == "".join(e["text"] for e in events if e["type"] == "delta").strip()

    detail = (await client.get(f"{C}/{cid}")).json()["data"]
    assert detail["conversation"]["title"] == "How much protein am I eating?"
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]

    # Stored for replay: user, assistant tool call, tool results, final answer.
    rows = await stored(cid)
    assert [r.role.value for r in rows] == ["user", "assistant", "tool", "assistant"]
    assert rows[0].content[0]["text"].startswith("[Context from the app")
    assert rows[2].content[0]["type"] == "tool_result"


class Recording:
    """Wraps the mock and records exactly what the model would receive."""

    name = "mock"
    model = "mock-coach-1"

    def __init__(self) -> None:
        self.calls: list[list[Message]] = []
        self._inner = MockLLMProvider()

    async def stream(
        self, *, system: str, messages: list[Message], tools: list[ToolSpec]
    ) -> AsyncIterator[LLMEvent]:
        self.calls.append(json.loads(json.dumps(messages)))
        async for event in self._inner.stream(system=system, messages=messages, tools=tools):
            yield event


async def test_next_turn_replays_history_exactly(
    make_client: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    recorder = Recording()
    monkeypatch.setattr(ai_routes, "get_llm_provider", lambda: recorder)
    client = await member(make_client)
    cid = await new_conversation(client)
    await ask(client, cid, "What's my goal?")
    first_turn = recorder.calls[-1]  # the final call of turn one, with tool results
    await ask(client, cid, "And my workout plan?")
    second_turn_start = recorder.calls[2]
    # Turn one, as the model saw it, plus its final answer, then the new question.
    assert second_turn_start[: len(first_turn)] == first_turn
    assert second_turn_start[len(first_turn)]["role"] == "assistant"
    assert second_turn_start[-1]["content"][1]["text"] == "And my workout plan?"


async def test_tools_only_ever_see_the_signed_in_user(make_client: ClientFactory) -> None:
    alice = await member(make_client, "alice@example.com")
    await log_food(alice, "paneer", 300)
    bob = await member(make_client, "bob@example.com")
    cid = await new_conversation(bob)
    events = await ask(bob, cid, "What did I eat for lunch?")
    rows = await stored(cid)
    tool_output = rows[2].content[0]["content"]
    assert "Paneer" not in tool_output and "Nothing logged" in tool_output
    assert "Nothing logged" in events[-1]["message"]["text"]

    # A model can't widen a tool's scope: unknown arguments are rejected.
    async with SessionFactory() as db:
        bob_user = await users.get_by_email(db, "bob@example.com")
        assert bob_user is not None
        output, is_error = await tools.execute(
            db, bob_user, "get_recent_meals", {"days": 3, "user_id": "someone-else"}
        )
        assert is_error and "user_id" in output

    # Other people's conversations don't exist as far as Alice is concerned.
    assert (await alice.get(f"{C}/{cid}")).status_code == 404
    assert (await alice.post(f"{C}/{cid}/messages", json={"text": "hi"})).status_code == 404
    assert (await alice.delete(f"{C}/{cid}")).status_code == 404


async def test_exercise_history_answers_with_real_sets(make_client: ClientFactory) -> None:
    client = await member(make_client)
    leg_press = (await client.get(f"{API}/workouts/exercises", params={"q": "leg press"})).json()[
        "data"
    ]["items"][0]
    session = (
        await client.post(f"{API}/workouts/sessions", json={"client_id": str(uuid4())})
    ).json()["data"]
    for n, (w, r) in enumerate([(50, 15), (50, 15), (55, 10)], start=1):
        await client.put(
            f"{API}/workouts/sessions/{session['id']}/sets/{uuid4()}",
            json={"exercise_id": leg_press["id"], "set_number": n, "weight_kg": w, "reps": r},
        )
    await client.post(f"{API}/workouts/sessions/{session['id']}/complete")

    cid = await new_conversation(client)
    events = await ask(client, cid, "How is my leg press going?")
    text = events[-1]["message"]["text"]
    assert "Leg press" in text and "55.0 kg x 10" in text
    assert "73.3" in text  # 55 x (1 + 10/30), estimated 1RM


class Forbidden:
    name = "forbidden"
    model = "none"

    def stream(self, **_: Any) -> AsyncIterator[LLMEvent]:
        raise AssertionError("the model must not be called")


async def test_high_risk_messages_skip_the_model(
    make_client: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ai_routes, "get_llm_provider", Forbidden)
    client = await member(make_client)
    cid = await new_conversation(client)
    events = await ask(client, cid, "I make myself throw up after meals")
    done = events[-1]["message"]
    assert done["safety"] is True and "14416" in done["text"]
    status = (await client.get(f"{API}/ai/status")).json()["data"]
    coach = next(q for q in status["quotas"] if q["feature"] == "coach")
    assert coach["used_today"] == 0  # the safety reply doesn't use the person's quota


class Broken:
    name = "broken"
    model = "broken-1"

    async def stream(self, **_: Any) -> AsyncIterator[LLMEvent]:
        yield TextDelta("Let me check ")
        raise ProviderError("PROVIDER_UNAVAILABLE", "The coach isn't available right now.")


async def test_provider_failure_keeps_the_conversation_usable(
    make_client: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = await member(make_client)
    cid = await new_conversation(client)
    monkeypatch.setattr(ai_routes, "get_llm_provider", Broken)
    events = await ask(client, cid, "What's my goal?")
    assert events[-1]["type"] == "error" and events[-1]["code"] == "PROVIDER_UNAVAILABLE"
    assert events[-1]["note"]["text"] == "The coach isn't available right now."

    monkeypatch.setattr(ai_routes, "get_llm_provider", MockLLMProvider)
    events = await ask(client, cid, "What's my goal?")
    assert events[-1]["type"] == "done"
    assert "weight loss" in events[-1]["message"]["text"]


async def test_limits_and_access(
    make_client: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    unverified = await signed_in(make_client, "new@example.com", verify=False)
    assert (await unverified.post(C)).status_code == 403

    monkeypatch.setattr(get_settings(), "ai_coach_daily_limit", 1)
    client = await member(make_client)
    cid = await new_conversation(client)
    await ask(client, cid, "What's my goal?")
    second = await client.post(f"{C}/{cid}/messages", json={"text": "And my plan?"})
    assert second.status_code == 429 and second.json()["error"]["code"] == "QUOTA_EXCEEDED"
    assert (await client.post(f"{C}/{cid}/messages", json={"text": ""})).status_code == 422

    monkeypatch.setattr(agent, "MAX_USER_TURNS", 1)
    monkeypatch.setattr(get_settings(), "ai_coach_daily_limit", 10)
    full = await client.post(f"{C}/{cid}/messages", json={"text": "More?"})
    assert full.status_code == 409 and full.json()["error"]["code"] == "CONVERSATION_FULL"

    assert (await client.delete(f"{C}/{cid}")).status_code == 200
    assert (await client.get(C)).json()["data"] == []


async def test_insights_endpoint(make_client: ClientFactory) -> None:
    client = await member(make_client)
    response = await client.get(f"{API}/ai/insights")
    assert response.status_code == 200
    assert response.json()["data"] == []  # nothing logged yet: no invented observations


def test_turn_result_text_joins_text_blocks() -> None:
    result = TurnResult(
        content=[{"type": "thinking", "thinking": ""}, {"type": "text", "text": "Hi"}],
        stop_reason="end_turn",
        model="m",
    )
    assert result.text == "Hi"
