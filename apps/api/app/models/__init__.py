"""Importing this package registers every model on Base.metadata (used by Alembic)."""

from app.models.audit import AuditLog
from app.models.auth import AuthToken, UserSession
from app.models.goal import Goal
from app.models.user import User, UserProfile

__all__ = ["AuditLog", "AuthToken", "Goal", "User", "UserProfile", "UserSession"]
