"""Production settings refuse unsafe combinations; host database URLs get the asyncpg driver."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

SAFE_PRODUCTION = {
    "app_env": "production",
    "jwt_secret": "x" * 40,
    "email_provider": "resend",
    "email_api_key": "key",
    "payment_provider": "razorpay",
    "razorpay_key_id": "id",
    "razorpay_key_secret": "secret",
    "razorpay_webhook_secret": "hook",
    "storage_provider": "s3",
    "job_queue": "postgres",
}


def test_a_complete_production_config_is_accepted() -> None:
    settings = Settings(_env_file=None, **SAFE_PRODUCTION)  # type: ignore[arg-type]
    assert settings.is_production and settings.cookie_secure


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"jwt_secret": "change-me"}, "JWT_SECRET"),
        ({"email_provider": "console"}, "EMAIL_PROVIDER"),
        ({"payment_provider": "mock"}, "PAYMENT_PROVIDER=mock"),
        ({"storage_provider": "local"}, "STORAGE_PROVIDER=s3"),
        ({"job_queue": "in_process"}, "JOB_QUEUE=postgres"),
    ],
)
def test_unsafe_production_settings_are_refused(override: dict[str, str], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Settings(_env_file=None, **{**SAFE_PRODUCTION, **override})  # type: ignore[arg-type]


@pytest.mark.parametrize("scheme", ["postgres://", "postgresql://", "postgresql+asyncpg://"])
def test_database_urls_use_asyncpg(scheme: str) -> None:
    settings = Settings(_env_file=None, database_url=f"{scheme}u:p@db:5432/fittrack")  # type: ignore[call-arg]
    assert settings.database_url == "postgresql+asyncpg://u:p@db:5432/fittrack"
