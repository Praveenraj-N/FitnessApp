from datetime import datetime, time
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import NotificationType


class NotificationOut(BaseModel):
    id: UUID
    type: NotificationType
    title: str
    body: str
    link: str | None
    read: bool
    created_at: datetime


class UnreadCount(BaseModel):
    unread: int


class PreferenceOut(BaseModel):
    type: NotificationType
    in_app: bool
    email: bool
    local_time: time | None = Field(description="Reminders only: local time in your timezone.")
    is_reminder: bool


class PreferenceIn(BaseModel):
    type: NotificationType
    in_app: bool
    email: bool = Field(default=False, description="Ignored for anything but reminders.")
    local_time: time | None = None


class PreferencesIn(BaseModel):
    preferences: list[PreferenceIn] = Field(min_length=1, max_length=len(NotificationType))
