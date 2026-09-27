"""Auth cookie names and helpers.

With secure cookies (production), access/CSRF cookies use the `__Host-` prefix (Path=/, no Domain)
and the refresh cookie uses `__Secure-`, since it is scoped to the auth path.
"""

from fastapi import Request, Response

from app.core.config import Settings

CSRF_HEADER = "X-CSRF-Token"


def access_cookie(settings: Settings) -> str:
    return "__Host-ft_access" if settings.cookie_secure else "ft_access"


def refresh_cookie(settings: Settings) -> str:
    return "__Secure-ft_refresh" if settings.cookie_secure else "ft_refresh"


def csrf_cookie(settings: Settings) -> str:
    return "__Host-ft_csrf" if settings.cookie_secure else "ft_csrf"


def session_hint_cookie(settings: Settings) -> str:
    return "__Host-ft_session" if settings.cookie_secure else "ft_session"


def refresh_cookie_path(settings: Settings) -> str:
    return f"{settings.api_prefix}/auth"


def set_session_cookies(
    response: Response, settings: Settings, access_token: str, refresh_token: str
) -> None:
    response.set_cookie(
        access_cookie(settings),
        access_token,
        max_age=settings.access_token_ttl_min * 60,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    response.set_cookie(
        refresh_cookie(settings),
        refresh_token,
        max_age=settings.refresh_token_ttl_days * 86400,
        path=refresh_cookie_path(settings),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    # Holds no secret. The refresh cookie is scoped to the auth path, so page requests can't see
    # it; this lets the web app's route guard know a session probably exists. The API never
    # trusts it.
    response.set_cookie(
        session_hint_cookie(settings),
        "1",
        max_age=settings.refresh_token_ttl_days * 86400,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )


def clear_session_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        access_cookie(settings), path="/", secure=settings.cookie_secure, httponly=True
    )
    response.delete_cookie(
        session_hint_cookie(settings), path="/", secure=settings.cookie_secure, httponly=True
    )
    response.delete_cookie(
        refresh_cookie(settings),
        path=refresh_cookie_path(settings),
        secure=settings.cookie_secure,
        httponly=True,
    )


def set_csrf_cookie(response: Response, settings: Settings, token: str) -> None:
    # Readable by the frontend so it can echo the value in the X-CSRF-Token header.
    response.set_cookie(
        csrf_cookie(settings),
        token,
        path="/",
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
    )


def client_ip(request: Request) -> str:
    # Behind a proxy, uvicorn's --forwarded-allow-ips rewrites request.client from X-Forwarded-For.
    return request.client.host if request.client else "unknown"


def user_agent(request: Request) -> str | None:
    ua = request.headers.get("user-agent")
    return ua[:500] if ua else None
