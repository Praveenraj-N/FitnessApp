"""In-app notifications, preferences and the reminder dispatcher.

Events (records, achievements, Premium changes) are created where they happen. Reminders are
created by `send_due_reminders`, which the worker runs every 15 minutes: each reminder goes out
once per local day, inside a 3-hour window after the chosen time, and only when it's still true
(nothing logged, no workout yet, no recent weigh-in).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import not_found
from app.integrations.email.base import EmailMessage
from app.integrations.email.service import render
from app.models.enums import AccountStatus, NotificationType
from app.models.notifications import Notification, NotificationPreference
from app.models.nutrition import FoodLog
from app.models.progress import BodyMeasurement
from app.models.user import User, UserProfile
from app.models.workouts import WorkoutPlan, WorkoutPlanDay, WorkoutSession
from app.schemas.common import Page
from app.schemas.notifications import NotificationOut, PreferenceIn, PreferenceOut

logger = structlog.get_logger(__name__)

T = NotificationType


@dataclass(frozen=True)
class Pref:
    in_app: bool
    email: bool
    local_time: time | None = None


# In-app reminders for meals and workouts are on by default; nothing is emailed until the
# person turns it on.
DEFAULTS: dict[NotificationType, Pref] = {
    T.MEAL_REMINDER: Pref(in_app=True, email=False, local_time=time(20, 0)),
    T.WORKOUT_REMINDER: Pref(in_app=True, email=False, local_time=time(18, 0)),
    T.WEIGH_IN_REMINDER: Pref(in_app=False, email=False, local_time=time(9, 0)),
    T.PR: Pref(in_app=True, email=False),
    T.ACHIEVEMENT: Pref(in_app=True, email=False),
    T.SUBSCRIPTION: Pref(in_app=True, email=False),
}
REMINDERS = (T.MEAL_REMINDER, T.WORKOUT_REMINDER, T.WEIGH_IN_REMINDER)
REMINDER_WINDOW = timedelta(hours=3)
WEIGH_IN_WEEKDAY = 6  # Sunday

_COPY: dict[NotificationType, tuple[str, str, str]] = {
    T.MEAL_REMINDER: (
        "Log today's meals",
        "Nothing is in your food diary today. A quick log keeps your calories on track.",
        "/nutrition",
    ),
    T.WORKOUT_REMINDER: (
        "Today is a training day",
        "Your plan has a workout today and you haven't started it yet.",
        "/workouts/today",
    ),
    T.WEIGH_IN_REMINDER: (
        "Time for your weekly weigh-in",
        "You haven't logged your weight this week. "
        "Weighing in at the same time of day gives a fairer trend.",
        "/progress/weight",
    ),
}


# --- Preferences ------------------------------------------------------------------------------


async def _stored(db: AsyncSession, user_ids: list[UUID]) -> dict[tuple[UUID, T], Pref]:
    if not user_ids:
        return {}
    rows = await db.scalars(
        select(NotificationPreference).where(NotificationPreference.user_id.in_(user_ids))
    )
    return {(r.user_id, r.type): Pref(r.in_app, r.email, r.local_time) for r in rows}


def _merged(stored: dict[tuple[UUID, T], Pref], user_id: UUID, kind: T) -> Pref:
    return stored.get((user_id, kind), DEFAULTS[kind])


async def get_preferences(db: AsyncSession, user: User) -> list[PreferenceOut]:
    stored = await _stored(db, [user.id])
    out = []
    for kind in NotificationType:
        pref = _merged(stored, user.id, kind)
        out.append(
            PreferenceOut(
                type=kind,
                in_app=pref.in_app,
                email=pref.email,
                local_time=pref.local_time,
                is_reminder=kind in REMINDERS,
            )
        )
    return out


async def set_preferences(
    db: AsyncSession, user: User, changes: list[PreferenceIn]
) -> list[PreferenceOut]:
    stored = await _stored(db, [user.id])
    for change in changes:
        current = _merged(stored, user.id, change.type)
        is_reminder = change.type in REMINDERS
        values = {
            "in_app": change.in_app,
            # Only reminders can be emailed; records and achievements stay in the app.
            "email": change.email and is_reminder,
            "local_time": (change.local_time or current.local_time) if is_reminder else None,
        }
        await db.execute(
            insert(NotificationPreference)
            .values(user_id=user.id, type=change.type, **values)
            .on_conflict_do_update(
                index_elements=[NotificationPreference.user_id, NotificationPreference.type],
                set_=values,
            )
        )
    await db.commit()
    return await get_preferences(db, user)


# --- Creating ---------------------------------------------------------------------------------


async def notify(
    db: AsyncSession,
    user_id: UUID,
    kind: NotificationType,
    *,
    title: str,
    body: str,
    link: str | None,
    dedupe_key: str,
) -> Notification | None:
    """Adds an event notification unless the person turned the type off. Doesn't commit."""
    pref = _merged(await _stored(db, [user_id]), user_id, kind)
    if not pref.in_app:
        return None
    return await _insert(db, user_id, kind, title, body, link, dedupe_key)


async def _insert(
    db: AsyncSession,
    user_id: UUID,
    kind: NotificationType,
    title: str,
    body: str,
    link: str | None,
    dedupe_key: str,
    *,
    read: bool = False,
) -> Notification | None:
    new_id = await db.scalar(
        insert(Notification)
        .values(
            user_id=user_id,
            type=kind,
            title=title[:120],
            body=body[:500],
            link=link,
            dedupe_key=dedupe_key,
            # Email-only reminders are kept (for de-duplication) but don't count as unread.
            read_at=datetime.now(UTC) if read else None,
        )
        .on_conflict_do_nothing(constraint="uq_notifications_user_id_dedupe_key")
        .returning(Notification.id)
    )
    return await db.get(Notification, new_id) if new_id else None


# --- Reminders --------------------------------------------------------------------------------


def _local_bounds(local_day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(local_day, time(0), tzinfo=tz)
    return start, start + timedelta(days=1)


async def _still_due(
    db: AsyncSession, user_id: UUID, kind: NotificationType, local_now: datetime
) -> bool:
    today = local_now.date()
    tz = local_now.tzinfo
    assert isinstance(tz, ZoneInfo)
    if kind is T.MEAL_REMINDER:
        logged = await db.scalar(
            select(exists().where(FoodLog.user_id == user_id, FoodLog.log_date == today))
        )
        return not logged
    if kind is T.WORKOUT_REMINDER:
        planned = await db.scalar(
            select(
                exists().where(
                    WorkoutPlan.user_id == user_id,
                    WorkoutPlan.is_active.is_(True),
                    WorkoutPlanDay.plan_id == WorkoutPlan.id,
                    WorkoutPlanDay.weekday == today.weekday(),
                )
            )
        )
        if not planned:
            return False
        start, end = _local_bounds(today, tz)
        trained = await db.scalar(
            select(
                exists().where(
                    WorkoutSession.user_id == user_id,
                    WorkoutSession.started_at >= start,
                    WorkoutSession.started_at < end,
                )
            )
        )
        return not trained
    # Weekly weigh-in.
    if today.weekday() != WEIGH_IN_WEEKDAY:
        return False
    recent = await db.scalar(
        select(
            exists().where(
                BodyMeasurement.user_id == user_id,
                BodyMeasurement.weight_kg.is_not(None),
                BodyMeasurement.measured_on > today - timedelta(days=7),
            )
        )
    )
    return not recent


def _in_window(local_now: datetime, at: time) -> bool:
    start = datetime.combine(local_now.date(), at, tzinfo=local_now.tzinfo)
    return start <= local_now < start + REMINDER_WINDOW


async def send_due_reminders(
    db: AsyncSession, settings: Settings, emails: list[EmailMessage], now: datetime | None = None
) -> int:
    """Creates the reminders that are due now. Safe to run as often as you like."""
    now = now or datetime.now(UTC)
    people = (
        await db.execute(
            select(User.id, User.email, User.email_verified_at, UserProfile.timezone)
            .join(UserProfile, UserProfile.user_id == User.id)
            .where(User.status == AccountStatus.ACTIVE)
        )
    ).all()
    stored = await _stored(db, [p.id for p in people])
    sent = 0
    for person in people:
        try:
            local_now = now.astimezone(ZoneInfo(person.timezone))
        except (KeyError, ValueError):
            continue
        for kind in REMINDERS:
            pref = _merged(stored, person.id, kind)
            email = pref.email and person.email_verified_at is not None
            if not (pref.in_app or email) or pref.local_time is None:
                continue
            if not _in_window(local_now, pref.local_time):
                continue
            if not await _still_due(db, person.id, kind, local_now):
                continue
            title, body, link = _COPY[kind]
            row = await _insert(
                db,
                person.id,
                kind,
                title,
                body,
                link,
                f"{kind.value}:{local_now.date().isoformat()}",
                read=not pref.in_app,
            )
            if row is None:
                continue  # already sent today
            sent += 1
            if email:
                row.emailed_at = now
                emails.append(
                    render(
                        "reminder",
                        person.email,
                        settings,
                        title=title,
                        body=body,
                        link=f"{settings.app_base_url}{link}",
                    )
                )
        await db.commit()
    return sent


# --- Reading ----------------------------------------------------------------------------------


def _out(n: Notification) -> NotificationOut:
    return NotificationOut(
        id=n.id,
        type=n.type,
        title=n.title,
        body=n.body,
        link=n.link,
        read=n.read_at is not None,
        created_at=n.created_at,
    )


async def list_for(
    db: AsyncSession, user: User, *, limit: int, offset: int
) -> Page[NotificationOut]:
    base = select(Notification).where(Notification.user_id == user.id)
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = await db.scalars(
        base.order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return Page(items=[_out(n) for n in rows], total=total)


async def unread_count(db: AsyncSession, user: User) -> int:
    return (
        await db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        )
    ) or 0


async def mark_read(db: AsyncSession, user: User, notification_id: UUID) -> None:
    row = await db.get(Notification, notification_id)
    if row is None or row.user_id != user.id:
        raise not_found("Notification not found.")
    if row.read_at is None:
        row.read_at = datetime.now(UTC)
        await db.commit()


async def mark_all_read(db: AsyncSession, user: User) -> int:
    result = await db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    await db.commit()
    return int(getattr(result, "rowcount", 0) or 0)


async def purge_old(db: AsyncSession, days: int = 90) -> int:
    """Read notifications older than `days` are deleted."""
    result = await db.execute(
        delete(Notification).where(
            Notification.read_at.is_not(None),
            Notification.created_at < datetime.now(UTC) - timedelta(days=days),
        )
    )
    await db.commit()
    return int(getattr(result, "rowcount", 0) or 0)
