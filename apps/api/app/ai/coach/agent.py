"""FitCoach conversations and the tool-use loop.

A turn: safety pre-filter → the model (streamed) → tools run for the signed-in user → the model
again, at most MAX_ROUNDS times within a wall-clock limit. Every message is stored exactly as
exchanged with the model, so the next turn replays the conversation unchanged.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.coach import safety, tools
from app.ai.coach.llm import LLMProvider, Message, TextDelta, TurnResult
from app.ai.coach.prompts import SYSTEM_PROMPT, context_line
from app.ai.common import ProviderError
from app.ai.usage import enforce, record
from app.core.config import get_settings
from app.core.errors import AppError, not_found
from app.models.ai import AIConversation, AIMessage
from app.models.enums import AIFeature, AIRole
from app.models.user import User
from app.repositories import users
from app.schemas.ai import ChatMessageOut, ConversationDetail, ConversationOut
from app.services.user_service import user_today

logger = structlog.get_logger(__name__)

MAX_ROUNDS = 6
MAX_USER_TURNS = 40
FAILED_REPLY = "Sorry, I couldn't finish that answer. Please try asking again."
REFUSED_REPLY = "I can't help with that one. Try asking about your food, training or progress."
Event = dict[str, Any]


# --- Conversations ----------------------------------------------------------------------------


def _conversation_out(c: AIConversation, count: int) -> ConversationOut:
    return ConversationOut(
        id=c.id, title=c.title, created_at=c.created_at, updated_at=c.updated_at, messages=count
    )


def _message_out(m: AIMessage) -> ChatMessageOut:
    return ChatMessageOut(
        id=m.id,
        role="user" if m.role is AIRole.USER else "assistant",
        text=m.display_text or "",
        tools_used=[tools.TOOLS[t].label for t in m.tools_used if t in tools.TOOLS],
        safety=m.safety_category is not None,
        created_at=m.created_at,
    )


async def _owned(db: AsyncSession, user: User, conversation_id: UUID) -> AIConversation:
    c = await db.get(AIConversation, conversation_id)
    if c is None or c.user_id != user.id:
        raise not_found("Conversation not found.")
    return c


async def _visible_count(db: AsyncSession, conversation_id: UUID) -> int:
    return (
        await db.scalar(
            select(func.count())
            .select_from(AIMessage)
            .where(
                AIMessage.conversation_id == conversation_id, AIMessage.display_text.is_not(None)
            )
        )
        or 0
    )


async def list_conversations(db: AsyncSession, user: User) -> list[ConversationOut]:
    rows = (
        await db.execute(
            select(AIConversation)
            .where(AIConversation.user_id == user.id)
            .order_by(AIConversation.updated_at.desc())
            .limit(50)
        )
    ).scalars()
    return [_conversation_out(c, await _visible_count(db, c.id)) for c in rows]


async def create_conversation(db: AsyncSession, user: User) -> ConversationOut:
    c = AIConversation(user_id=user.id, title="New conversation")
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return _conversation_out(c, 0)


async def _messages(db: AsyncSession, conversation_id: UUID) -> list[AIMessage]:
    rows = await db.execute(
        select(AIMessage)
        .where(AIMessage.conversation_id == conversation_id)
        .order_by(AIMessage.created_at, AIMessage.id)
    )
    return list(rows.scalars())


async def get_conversation(
    db: AsyncSession, user: User, conversation_id: UUID
) -> ConversationDetail:
    c = await _owned(db, user, conversation_id)
    visible = [m for m in await _messages(db, c.id) if m.display_text is not None]
    return ConversationDetail(
        conversation=_conversation_out(c, len(visible)),
        messages=[_message_out(m) for m in visible],
    )


async def delete_conversation(db: AsyncSession, user: User, conversation_id: UUID) -> None:
    c = await _owned(db, user, conversation_id)
    await db.execute(delete(AIConversation).where(AIConversation.id == c.id))
    await db.commit()


# --- A turn -----------------------------------------------------------------------------------


async def prepare_turn(db: AsyncSession, user: User, conversation_id: UUID) -> None:
    """Checks that must fail as a normal JSON error before the event stream starts."""
    c = await _owned(db, user, conversation_id)
    turns = await db.scalar(
        select(func.count())
        .select_from(AIMessage)
        .where(
            AIMessage.conversation_id == c.id,
            AIMessage.role == AIRole.USER,
            AIMessage.display_text.is_not(None),
        )
    )
    if (turns or 0) >= MAX_USER_TURNS:
        raise AppError(
            "CONVERSATION_FULL", "This conversation is full. Start a new one to keep going.", 409
        )
    await enforce(db, user, AIFeature.COACH)


def _title(text: str) -> str:
    text = " ".join(text.split())
    if len(text) <= 60:
        return text
    return text[:60].rsplit(" ", 1)[0] + "…"


def _add(db: AsyncSession, conversation_id: UUID, role: AIRole, **fields: Any) -> AIMessage:
    # Explicit timestamps keep messages in the order they happened, even within one commit.
    message = AIMessage(
        conversation_id=conversation_id, role=role, created_at=datetime.now(UTC), **fields
    )
    db.add(message)
    return message


def _history(rows: list[AIMessage]) -> list[Message]:
    """The model's view: everything except exchanges the safety filter answered."""
    return [
        {"role": "assistant" if m.role is AIRole.ASSISTANT else "user", "content": m.content}
        for m in rows
        if m.safety_category is None
    ]


async def _context(db: AsyncSession, user: User) -> str:
    profile = await users.get_profile(db, user.id)
    today = user_today(profile)
    return context_line(
        today=today.isoformat(),
        weekday=today.strftime("%A"),
        units=profile.unit_system.value if profile else "metric",
        first_name=user.name.split()[0] if user.name else None,
    )


def _tool_label(name: str) -> str:
    return tools.TOOLS[name].label if name in tools.TOOLS else name


async def _safety_reply(
    db: AsyncSession, cid: UUID, text: str, flagged: safety.SafetyResult
) -> AIMessage:
    content = [{"type": "text", "text": text}]
    _add(db, cid, AIRole.USER, content=content, display_text=text, safety_category=flagged.category)
    reply = _add(
        db,
        cid,
        AIRole.ASSISTANT,
        content=[{"type": "text", "text": flagged.reply}],
        display_text=flagged.reply,
        safety_category=flagged.category,
    )
    await db.commit()
    logger.info("coach_safety_reply", category=flagged.category)
    return reply


async def _run_tools(
    db: AsyncSession, user: User, result: TurnResult, used: list[str]
) -> list[dict[str, Any]]:
    results = []
    for call in result.tool_calls:
        output, is_error = await tools.execute(db, user, call.name, call.input)
        if not is_error and call.name not in used:
            used.append(call.name)
        results.append(
            {"type": "tool_result", "tool_use_id": call.id, "content": output, "is_error": is_error}
        )
    return results


async def _save_round(
    db: AsyncSession,
    cid: UUID,
    provider: str,
    result: TurnResult,
    results: list[dict[str, Any]],
) -> None:
    """The model's turn and its tool results are saved together, so the stored history never
    ends on an unanswered tool call."""
    _add(
        db,
        cid,
        AIRole.ASSISTANT,
        content=result.content,
        tools_used=[c.name for c in result.tool_calls],
        provider=provider,
        model=result.model,
    )
    _add(db, cid, AIRole.TOOL, content=results)
    await db.commit()


async def run_turn(  # noqa: PLR0915 - one readable loop: stream, record, run tools, repeat
    db: AsyncSession, user: User, conversation_id: UUID, text: str, provider: LLMProvider
) -> AsyncIterator[Event]:
    """Yields events for the client: delta, tool, done or error."""
    conversation = await _owned(db, user, conversation_id)
    cid = conversation.id
    if conversation.title == "New conversation":
        conversation.title = _title(text)
    conversation.updated_at = datetime.now(UTC)

    flagged = safety.check(text)
    if flagged is not None:
        reply = await _safety_reply(db, cid, text, flagged)
        yield {"type": "delta", "text": flagged.reply}
        yield {"type": "done", "message": _message_out(reply).model_dump(mode="json")}
        return

    history = _history(await _messages(db, cid))
    user_content = [
        {"type": "text", "text": await _context(db, user)},
        {"type": "text", "text": text},
    ]
    _add(db, cid, AIRole.USER, content=user_content, display_text=text)
    await db.commit()
    messages: list[Message] = [*history, {"role": "user", "content": user_content}]

    specs = tools.tool_specs()
    turn_text: list[str] = []
    used: list[str] = []
    try:
        async with asyncio.timeout(get_settings().ai_coach_turn_timeout_s):
            for _ in range(MAX_ROUNDS):
                result: TurnResult | None = None
                call_started = time.monotonic()
                async for event in provider.stream(
                    system=SYSTEM_PROMPT, messages=messages, tools=specs
                ):
                    if isinstance(event, TextDelta):
                        turn_text.append(event.text)
                        yield {"type": "delta", "text": event.text}
                    else:
                        result = event
                assert result is not None, "provider ended without a result"
                latency = int((time.monotonic() - call_started) * 1000)
                record(
                    db,
                    user_id=user.id,
                    feature=AIFeature.COACH,
                    provider=provider.name,
                    model=result.model,
                    usage=result.usage,
                    latency_ms=latency,
                )

                if not (result.tool_calls and result.stop_reason == "tool_use"):
                    final = "".join(turn_text).strip() or REFUSED_REPLY
                    message = _add(
                        db,
                        cid,
                        AIRole.ASSISTANT,
                        content=result.content,
                        display_text=final,
                        tools_used=used,
                        provider=provider.name,
                        model=result.model,
                    )
                    await db.commit()
                    logger.info("coach_turn", tools=used, stop_reason=result.stop_reason)
                    yield {"type": "done", "message": _message_out(message).model_dump(mode="json")}
                    return

                for call in result.tool_calls:
                    yield {"type": "tool", "name": call.name, "label": _tool_label(call.name)}
                results = await _run_tools(db, user, result, used)
                await _save_round(db, cid, provider.name, result, results)
                messages += [
                    {"role": "assistant", "content": result.content},
                    {"role": "user", "content": results},
                ]
            raise ProviderError("TOO_MANY_STEPS", FAILED_REPLY)
    except (ProviderError, TimeoutError) as exc:
        code = exc.code if isinstance(exc, ProviderError) else "TIMEOUT"
        message_text = exc.message if isinstance(exc, ProviderError) else FAILED_REPLY
        logger.warning("coach_turn_failed", code=code)
    except Exception:
        logger.exception("coach_turn_crashed")
        code, message_text = "INTERNAL_ERROR", FAILED_REPLY
    await db.rollback()
    note = _add(
        db,
        cid,
        AIRole.ASSISTANT,
        content=[{"type": "text", "text": message_text}],
        display_text=message_text,
    )
    await db.commit()
    yield {
        "type": "error",
        "code": code,
        "message": message_text,
        "note": _message_out(note).model_dump(mode="json"),
    }


def sse(event: Event) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event, separators=(',', ':'))}\n\n"
