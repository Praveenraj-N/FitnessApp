"""Recurring maintenance, run by the worker's scheduler (`app.worker`).

Each task is also an ordinary job, so an operator can run one by hand with the CLI.
"""

from dataclasses import dataclass
from datetime import timedelta

import structlog
from sqlalchemy import delete, func

from app.ai import food_scan_service
from app.core.config import get_settings
from app.database.session import SessionFactory
from app.integrations.email.base import EmailMessage
from app.integrations.email.service import deliver, get_email_sender
from app.integrations.payments.service import get_payment_provider
from app.integrations.storage.service import get_storage
from app.jobs.queue import job
from app.models.jobs import Job
from app.services import account_service, billing_service, notification_service

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Scheduled:
    job: str
    every: timedelta


SCHEDULE = [
    Scheduled("send_reminders", timedelta(minutes=15)),
    Scheduled("reconcile_subscriptions", timedelta(hours=6)),
    Scheduled("purge_accounts", timedelta(hours=24)),
    Scheduled("purge_scans", timedelta(hours=24)),
    Scheduled("purge_notifications", timedelta(hours=24)),
    Scheduled("purge_finished_jobs", timedelta(hours=24)),
]


async def _send(emails: list[EmailMessage]) -> None:
    sender = get_email_sender()
    for message in emails:
        await deliver(sender, message)


@job("send_reminders")
async def send_reminders() -> None:
    emails: list[EmailMessage] = []
    async with SessionFactory() as db:
        count = await notification_service.send_due_reminders(db, get_settings(), emails)
    await _send(emails)
    logger.info("reminders_sent", count=count, emailed=len(emails))


@job("reconcile_subscriptions")
async def reconcile_subscriptions() -> None:
    async with SessionFactory() as db:
        count = await billing_service.reconcile(db, get_payment_provider())
    logger.info("subscriptions_reconciled", count=count)


@job("purge_accounts")
async def purge_accounts() -> None:
    emails: list[EmailMessage] = []
    async with SessionFactory() as db:
        count = await account_service.purge_due(
            db, get_settings(), get_payment_provider(), get_storage(), emails
        )
    await _send(emails)
    logger.info("accounts_purged", count=count)


@job("purge_scans")
async def purge_scans() -> None:
    days = get_settings().scan_retention_days
    async with SessionFactory() as db:
        count = await food_scan_service.purge_old(db, get_storage(), days=days)
    logger.info("scans_purged", count=count, days=days)


@job("purge_notifications")
async def purge_notifications() -> None:
    async with SessionFactory() as db:
        count = await notification_service.purge_old(db)
    logger.info("notifications_purged", count=count)


@job("purge_finished_jobs")
async def purge_finished_jobs() -> None:
    """Done jobs are kept 7 days and failed ones 30, for debugging."""
    async with SessionFactory() as db:
        now = func.now()
        await db.execute(
            delete(Job).where(Job.status == "done", Job.finished_at < now - timedelta(days=7))
        )
        await db.execute(
            delete(Job).where(Job.status == "failed", Job.finished_at < now - timedelta(days=30))
        )
        await db.commit()
