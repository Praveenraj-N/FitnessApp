"""Request ID + access logging, security headers, and double-submit CSRF protection.

Pure ASGI middleware (no BaseHTTPMiddleware) so request bodies, streaming and background tasks
are untouched.
"""

import hmac
import time
from http.cookies import SimpleCookie

import structlog
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings
from app.core.cookies import CSRF_HEADER, csrf_cookie
from app.utils.ids import uuid7

logger = structlog.get_logger("http")

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = str(uuid7())
        scope.setdefault("state", {})["request_id"] = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.perf_counter()
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            logger.info(
                "request",
                method=scope["method"],
                path=scope["path"],
                status=status_code,
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
            )


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.hsts = settings.is_production

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")
                headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
                headers.setdefault("Cache-Control", "no-store")
                if self.hsts:
                    headers.setdefault(
                        "Strict-Transport-Security", "max-age=63072000; includeSubDomains"
                    )
            await send(message)

        await self.app(scope, receive, send_wrapper)


class CsrfMiddleware:
    """Unsafe methods under the API prefix must echo the CSRF cookie in the X-CSRF-Token header.

    Webhooks are exempt (they authenticate with provider signatures, and send no cookies).
    """

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.prefix = settings.api_prefix
        self.exempt_prefixes = (f"{settings.api_prefix}/webhooks/",)
        self.cookie_name = csrf_cookie(settings)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] in _SAFE_METHODS
            or not scope["path"].startswith(self.prefix)
            or scope["path"].startswith(self.exempt_prefixes)
        ):
            await self.app(scope, receive, send)
            return

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        header_token = headers.get(CSRF_HEADER.lower(), "")
        cookie_token = ""
        if raw_cookie := headers.get("cookie"):
            jar = SimpleCookie()
            jar.load(raw_cookie)
            if self.cookie_name in jar:
                cookie_token = jar[self.cookie_name].value

        if (
            not header_token
            or not cookie_token
            or not hmac.compare_digest(header_token, cookie_token)
        ):
            request_id = scope.get("state", {}).get("request_id")
            response = JSONResponse(
                {
                    "success": False,
                    "error": {
                        "code": "CSRF_FAILED",
                        "message": "Your session security check failed. Refresh and try again.",
                        "request_id": request_id,
                    },
                },
                status_code=403,
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
