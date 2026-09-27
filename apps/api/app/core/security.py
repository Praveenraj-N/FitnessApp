import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from app.core.config import Settings

_JWT_ALGORITHM = "HS256"
_password_hash = PasswordHash.recommended()  # Argon2id

# Verified against when the account doesn't exist, so response timing doesn't reveal it.
_DUMMY_HASH = _password_hash.hash(secrets.token_urlsafe(16))

PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str | None) -> tuple[bool, str | None]:
    """Returns (is_valid, new_hash_if_parameters_changed)."""
    if password_hash is None:
        _password_hash.verify(password, _DUMMY_HASH)
        return False, None
    return _password_hash.verify_and_update(password, password_hash)


def burn_password_check_time(password: str) -> None:
    _password_hash.verify(password, _DUMMY_HASH)


@lru_cache
def _common_passwords() -> frozenset[str]:
    path = Path(__file__).parent / "data" / "common_passwords.txt"
    return frozenset(path.read_text(encoding="utf-8").splitlines())


def password_problem(password: str, email: str | None = None) -> str | None:
    """Returns a user-facing reason the password is unacceptable, or None (NIST 800-63B)."""
    if len(password) < PASSWORD_MIN_LENGTH:
        return f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
    if len(password) > PASSWORD_MAX_LENGTH:
        return f"Password must be at most {PASSWORD_MAX_LENGTH} characters."
    lowered = password.lower()
    if lowered in _common_passwords():
        return "This password is too common. Choose something harder to guess."
    if email and lowered in {email.lower(), email.split("@")[0].lower()}:
        return "Password must not be your email address."
    return None


def generate_token() -> str:
    """256-bit URL-safe random token for refresh, verification and reset links."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


@dataclass(frozen=True)
class AccessClaims:
    user_id: UUID
    session_family_id: UUID
    role: str


def create_access_token(
    settings: Settings, user_id: UUID, session_family_id: UUID, role: str
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "sid": str(session_family_id),
        "role": role,
        "jti": secrets.token_hex(8),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_ttl_min),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=_JWT_ALGORITHM)


def decode_access_token(settings: Settings, token: str) -> AccessClaims | None:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[_JWT_ALGORITHM],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={"require": ["sub", "sid", "exp", "iat", "iss", "aud"]},
        )
        return AccessClaims(UUID(payload["sub"]), UUID(payload["sid"]), str(payload["role"]))
    except (jwt.PyJWTError, ValueError, KeyError):
        return None
