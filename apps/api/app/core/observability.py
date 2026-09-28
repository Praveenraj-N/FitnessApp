"""Optional error reporting. With SENTRY_DSN empty (the default) nothing is sent anywhere."""

import sentry_sdk
import structlog

from app.core.config import Settings

logger = structlog.get_logger(__name__)

# Never forward these to a third party, even inside error reports.
_SCRUB_HEADERS = {"authorization", "cookie", "set-cookie", "x-csrf-token", "x-razorpay-signature"}


def _before_send(event: dict, _hint: dict) -> dict:  # type: ignore[type-arg]
    request = event.get("request") or {}
    headers = request.get("headers") or {}
    for key in list(headers):
        if key.lower() in _SCRUB_HEADERS:
            headers[key] = "[removed]"
    # Request bodies can hold passwords, health data and meal photos.
    request.pop("data", None)
    request.pop("cookies", None)
    event.pop("user", None)
    return event


def init_sentry(settings: Settings, *, component: str) -> None:
    if not settings.sentry_dsn:
        return
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env.value,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,
        max_request_body_size="never",
        before_send=_before_send,  # type: ignore[arg-type]
    )
    sentry_sdk.set_tag("component", component)
    logger.info("sentry_enabled", component=component)
