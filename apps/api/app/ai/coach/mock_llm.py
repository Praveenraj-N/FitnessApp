"""A scripted stand-in for the coach model, used in development and tests.

It picks a tool from keywords in the question, then summarises what the tool returned. Replies
are clearly labelled as demo output. It exercises the real agent loop, tools, persistence and
streaming without calling a model.
"""

import asyncio
import json
import re
from collections.abc import AsyncIterator
from datetime import date, timedelta
from typing import Any

from app.ai.coach.llm import LLMEvent, Message, TextDelta, ToolCall, ToolSpec, TurnResult
from app.ai.common import Usage

DEMO_NOTE = "(Demo mode: this reply comes from a simple script, not an AI model.)"
_EXERCISES = ["leg press", "squat", "bench press", "deadlift", "overhead press", "pull-up", "row"]
_CONTEXT = re.compile(r"today is \w+, (\d{4}-\d{2}-\d{2})")


def _last_user_text(messages: list[Message]) -> str:
    content = messages[-1]["content"]
    if isinstance(content, str):
        return content
    return " ".join(b.get("text", "") for b in content if b.get("type") == "text")


def _pick_tool(text: str) -> tuple[str, dict[str, Any]]:  # noqa: PLR0911
    lower = text.lower()
    match = _CONTEXT.search(text)
    today = date.fromisoformat(match.group(1)) if match else date.today()
    question = lower.split("]", 1)[-1]  # ignore the app's context line
    for name in _EXERCISES:
        if name in question:
            return "get_exercise_history", {"exercise": name}
    if any(w in question for w in ("meal", "breakfast", "lunch", "dinner")):
        return "get_recent_meals", {"days": 3}
    if any(w in question for w in ("protein", "calorie", "eat", "diet", "macro")):
        start = (today - timedelta(days=6)).isoformat()
        return "get_nutrition_summary", {"start_date": start, "end_date": today.isoformat()}
    if "weigh" in question:
        return "get_weight_history", {"days": 90}
    if "record" in question:
        return "get_personal_records", {}
    if any(w in question for w in ("workout", "train", "plan", "gym")):
        return "get_workout_schedule", {}
    return "get_user_profile", {}


def _summarise(name: str, result: dict[str, Any]) -> str:  # noqa: PLR0911
    if result.get("error"):
        return f"I couldn't read that data: {result['error']}"
    if result.get("note"):
        return str(result["note"])
    if name == "get_nutrition_summary":
        avg = result.get("average_on_logged_days", {})
        return (
            f"Over the last week you logged food on {result['days_logged']} days, averaging about "
            f"{avg.get('calories', 0):.0f} kcal and {avg.get('protein_g', 0):.0f} g protein. You "
            f"reached your protein target on {result['protein_target_days']} of those days."
        )
    if name == "get_exercise_history":
        last = result["sessions"][0]
        return (
            f"You've logged {result['exercise']} {result['sessions_logged']} times. Last time "
            f"({last['date']}): {', '.join(last['sets'])}, estimated 1RM about "
            f"{last['estimated_1rm_kg']} kg."
        )
    if name == "get_weight_history":
        return (
            f"Your trend weight is about {result['trend_kg']} kg from {result['weigh_ins']} "
            f"weigh-ins, changing {result['weekly_rate_kg']} kg a week."
        )
    if name == "get_workout_schedule":
        week = result["week"]
        return (
            f"Your plan is {result['active_plan']}. This week you've done {week['completed']} of "
            f"{week['target']} workouts."
        )
    if name == "get_user_profile":
        goal = str(result["goal"]).replace("_", " ")
        diet = str(result["diet_preference"]).replace("_", "-")
        return f"Your goal is {goal} and your diet is {diet}."
    return "Here's what I found: " + json.dumps(result)[:300]


class MockLLMProvider:
    name = "mock"
    model = "mock-coach-1"

    async def stream(
        self, *, system: str, messages: list[Message], tools: list[ToolSpec]
    ) -> AsyncIterator[LLMEvent]:
        last = messages[-1]["content"]
        results = (
            [b for b in last if isinstance(b, dict) and b.get("type") == "tool_result"]
            if isinstance(last, list)
            else []
        )
        if not results:
            name, args = _pick_tool(_last_user_text(messages))
            call_id = f"toolu_mock_{len(messages)}"
            yield TurnResult(
                content=[{"type": "tool_use", "id": call_id, "name": name, "input": args}],
                stop_reason="tool_use",
                model=self.model,
                usage=Usage(),
                tool_calls=[ToolCall(call_id, name, args)],
            )
            return
        # Which tool produced these results: look it up in the previous assistant turn.
        calls = {b["id"]: b["name"] for b in messages[-2]["content"] if b.get("type") == "tool_use"}
        parts = [
            _summarise(calls.get(r["tool_use_id"], ""), json.loads(r["content"])) for r in results
        ]
        text = f"{' '.join(parts)} {DEMO_NOTE}"
        for word in re.findall(r"\S+\s*", text):
            await asyncio.sleep(0)
            yield TextDelta(word)
        yield TurnResult(
            content=[{"type": "text", "text": text}], stop_reason="end_turn", model=self.model
        )
