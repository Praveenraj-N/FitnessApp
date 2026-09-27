from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_token,
    hash_password,
    hash_token,
    password_problem,
    verify_password,
)
from app.utils.ids import uuid7


def test_password_policy() -> None:
    assert password_problem("short") is not None
    assert password_problem("x" * 129) is not None
    assert password_problem("password123") is not None  # on the common-password list
    assert password_problem("Password123") is not None  # list check is case-insensitive
    assert password_problem("someone@example.com", "someone@example.com") is not None
    assert password_problem("correct-horse-battery", "someone@example.com") is None


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("correct-horse-battery")
    assert hashed.startswith("$argon2id$")
    assert verify_password("correct-horse-battery", hashed)[0]
    assert not verify_password("wrong-password-here", hashed)[0]
    assert not verify_password("anything-at-all", None)[0]


def test_tokens_are_random_and_hashed() -> None:
    a, b = generate_token(), generate_token()
    assert a != b
    assert len(a) >= 43
    assert hash_token(a) == hash_token(a)
    assert len(hash_token(a)) == 32


def test_access_token_roundtrip_and_tamper() -> None:
    settings = get_settings()
    user_id, family = uuid4(), uuid4()
    token = create_access_token(settings, user_id, family, "user")
    claims = decode_access_token(settings, token)
    assert claims is not None
    assert (claims.user_id, claims.session_family_id, claims.role) == (user_id, family, "user")
    assert decode_access_token(settings, token[:-2] + "xx") is None


def test_access_token_rejects_expired_and_foreign() -> None:
    settings = get_settings()
    now = datetime.now(UTC)
    base = {
        "sub": str(uuid4()),
        "sid": str(uuid4()),
        "role": "user",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now - timedelta(hours=1),
    }
    expired = jwt.encode({**base, "exp": now - timedelta(minutes=1)}, settings.jwt_secret)
    wrong_key = jwt.encode(
        {**base, "exp": now + timedelta(minutes=5)}, "a-completely-different-secret-key-0123456789"
    )
    wrong_aud = jwt.encode(
        {**base, "aud": "someone-else", "exp": now + timedelta(minutes=5)}, settings.jwt_secret
    )
    unsigned = jwt.encode({**base, "exp": now + timedelta(minutes=5)}, None, algorithm="none")
    for token in (expired, wrong_key, wrong_aud, unsigned):
        assert decode_access_token(settings, token) is None


def test_uuid7_is_version_7_and_time_ordered() -> None:
    ids = [uuid7() for _ in range(50)]
    assert all(u.version == 7 for u in ids)
    assert all(u.variant == "specified in RFC 4122" for u in ids)
    timestamps = [u.int >> 80 for u in ids]
    assert timestamps == sorted(timestamps)
