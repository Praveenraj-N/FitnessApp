from functools import lru_cache
from pathlib import Path
from typing import Any

import structlog
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from app.core.config import EmailProvider, Settings, get_settings
from app.integrations.email.adapters import (
    ConsoleEmailSender,
    MemoryEmailSender,
    ResendEmailSender,
    SmtpEmailSender,
    recipient_domain,
)
from app.integrations.email.base import EmailMessage, EmailSender

logger = structlog.get_logger(__name__)

_templates = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html"]),
    undefined=StrictUndefined,
)

_SUBJECTS = {
    "verify_email": "Verify your email for {app}",
    "reset_password": "Reset your {app} password",
    "account_exists": "You already have a {app} account",
    "password_changed": "Your {app} password was changed",
    "account_deletion_scheduled": "Your {app} account will be deleted",
    "account_deleted": "Your {app} account has been deleted",
    "reminder": "Reminder from {app}",
}


@lru_cache
def get_email_sender() -> EmailSender:
    settings = get_settings()
    match settings.email_provider:
        case EmailProvider.CONSOLE:
            return ConsoleEmailSender()
        case EmailProvider.MEMORY:
            return MemoryEmailSender()
        case EmailProvider.SMTP:
            return SmtpEmailSender(settings.smtp_host, settings.smtp_port, settings.email_from)
        case EmailProvider.RESEND:
            return ResendEmailSender(settings.email_api_key, settings.email_from)


def render(template: str, to: str, settings: Settings, **context: Any) -> EmailMessage:
    ctx = {"app_name": settings.app_name, "app_url": settings.app_base_url, **context}
    return EmailMessage(
        to=to,
        subject=_SUBJECTS[template].format(app=settings.app_name),
        html=_templates.get_template(f"{template}.html").render(ctx),
        text=_templates.get_template(f"{template}.txt").render(ctx),
    )


async def deliver(sender: EmailSender, message: EmailMessage) -> None:
    """Background-task entry point. Failures are logged, never raised to the client."""
    try:
        await sender.send(message)
    except Exception:
        # Log the domain only; the full address is personal data.
        logger.exception(
            "email_send_failed", subject=message.subject, domain=recipient_domain(message.to)
        )
