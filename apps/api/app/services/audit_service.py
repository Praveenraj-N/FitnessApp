from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cookies import client_ip, user_agent
from app.models.audit import AuditLog


@dataclass(frozen=True)
class RequestContext:
    ip: str | None
    user_agent: str | None

    @classmethod
    def from_request(cls, request: Request) -> "RequestContext":
        return cls(ip=client_ip(request), user_agent=user_agent(request))


def record(
    db: AsyncSession,
    action: str,
    ctx: RequestContext,
    actor_user_id: UUID | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Adds an audit row to the caller's transaction; it commits (or rolls back) with the action."""
    ip = ctx.ip if ctx.ip and ctx.ip != "unknown" else None
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip=ip,
            user_agent=ctx.user_agent,
            metadata_=metadata or {},
        )
    )
