from email.message import EmailMessage as MimeMessage
from email.utils import parseaddr

import aiosmtplib
import httpx
import structlog

from app.integrations.email.base import EmailMessage

logger = structlog.get_logger(__name__)


class ConsoleEmailSender:
    """Development only: logs the plain-text email (including links) instead of sending it."""

    async def send(self, message: EmailMessage) -> None:
        logger.info("email_console", to=message.to, subject=message.subject, body=message.text)


class MemoryEmailSender:
    """Test only: keeps sent messages in memory for assertions."""

    def __init__(self) -> None:
        self.outbox: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> None:
        self.outbox.append(message)


class SmtpEmailSender:
    """Plain SMTP. Used with Mailpit locally (no TLS/auth); production should use Resend or TLS."""

    def __init__(self, host: str, port: int, sender: str) -> None:
        self._host = host
        self._port = port
        self._sender = sender

    async def send(self, message: EmailMessage) -> None:
        mime = MimeMessage()
        mime["From"] = self._sender
        mime["To"] = message.to
        mime["Subject"] = message.subject
        mime.set_content(message.text)
        mime.add_alternative(message.html, subtype="html")
        await aiosmtplib.send(mime, hostname=self._host, port=self._port, timeout=10)


class ResendEmailSender:
    _URL = "https://api.resend.com/emails"

    def __init__(self, api_key: str, sender: str) -> None:
        self._api_key = api_key
        self._sender = sender

    async def send(self, message: EmailMessage) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                self._URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "from": self._sender,
                    "to": [message.to],
                    "subject": message.subject,
                    "html": message.html,
                    "text": message.text,
                },
            )
            response.raise_for_status()


def recipient_domain(address: str) -> str:
    return parseaddr(address)[1].rpartition("@")[2]
