from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse

from app.ai.coach import agent
from app.ai.insights import service as insights_service
from app.ai.insights.rules import Insight
from app.ai.providers import get_llm_provider
from app.ai.usage import quota
from app.api.deps import AppSettings, CoachUser, CurrentUser, DbSession, Limiter
from app.core.config import AIProvider
from app.database.session import SessionFactory
from app.models.enums import AIFeature
from app.models.user import User
from app.schemas.ai import (
    AIStatus,
    ConversationDetail,
    ConversationOut,
    MessageCreate,
)
from app.schemas.common import Envelope, Message, ok

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/status", response_model=Envelope[AIStatus])
async def ai_status(user: CurrentUser, db: DbSession, settings: AppSettings) -> Envelope[AIStatus]:
    """Which providers are active (mock = demo mode) and today's remaining quota."""
    return ok(
        AIStatus(
            vision_provider=settings.ai_vision_provider.value,
            coach_provider=settings.ai_llm_provider.value,
            is_demo=AIProvider.MOCK in (settings.ai_vision_provider, settings.ai_llm_provider),
            requires_verified_email=not user.email_verified,
            quotas=[
                await quota(db, user, AIFeature.FOOD_SCAN),
                await quota(db, user, AIFeature.COACH),
            ],
        )
    )


@router.get("/conversations", response_model=Envelope[list[ConversationOut]])
async def list_conversations(user: CurrentUser, db: DbSession) -> Envelope[list[ConversationOut]]:
    return ok(await agent.list_conversations(db, user))


@router.post(
    "/conversations",
    status_code=status.HTTP_201_CREATED,
    response_model=Envelope[ConversationOut],
)
async def create_conversation(user: CoachUser, db: DbSession) -> Envelope[ConversationOut]:
    return ok(await agent.create_conversation(db, user))


@router.get("/conversations/{conversation_id}", response_model=Envelope[ConversationDetail])
async def get_conversation(
    conversation_id: UUID, user: CurrentUser, db: DbSession
) -> Envelope[ConversationDetail]:
    return ok(await agent.get_conversation(db, user, conversation_id))


@router.delete("/conversations/{conversation_id}", response_model=Envelope[Message])
async def delete_conversation(
    conversation_id: UUID, user: CurrentUser, db: DbSession
) -> Envelope[Message]:
    await agent.delete_conversation(db, user, conversation_id)
    return ok(Message(message="Conversation deleted."))


@router.post(
    "/conversations/{conversation_id}/messages",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Server-sent events"}},
)
async def send_message(
    conversation_id: UUID, data: MessageCreate, user: CoachUser, db: DbSession, limiter: Limiter
) -> StreamingResponse:
    """Streams the reply as server-sent events: `delta` (text), `tool` (what the coach is
    checking), then `done` with the saved message, or `error`."""
    await limiter.check("10/minute", "coach:user", str(user.id))
    await agent.prepare_turn(db, user, conversation_id)
    user_id = user.id

    async def events() -> AsyncIterator[str]:
        # The stream outlives the request's DB session, so it opens its own.
        async with SessionFactory() as session:
            owner = await session.get(User, user_id)
            assert owner is not None
            async for event in agent.run_turn(
                session, owner, conversation_id, data.text.strip(), get_llm_provider()
            ):
                yield agent.sse(event)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/insights", response_model=Envelope[list[Insight]])
async def get_insights(user: CurrentUser, db: DbSession) -> Envelope[list[Insight]]:
    """Rule-based observations from recent logs, each with the numbers behind it. No model call."""
    return ok(await insights_service.insights(db, user))
