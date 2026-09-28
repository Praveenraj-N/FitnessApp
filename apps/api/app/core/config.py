from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

API_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = API_DIR.parents[1]

_PLACEHOLDER_SECRETS = {"", "change-me", "changeme", "secret", "dev-secret"}


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class StorageProvider(StrEnum):
    LOCAL = "local"
    S3 = "s3"


class AIProvider(StrEnum):
    ANTHROPIC = "anthropic"
    MOCK = "mock"


class PaymentProvider(StrEnum):
    MOCK = "mock"
    RAZORPAY = "razorpay"


class EmailProvider(StrEnum):
    CONSOLE = "console"
    MEMORY = "memory"
    SMTP = "smtp"
    RESEND = "resend"


class JobQueueKind(StrEnum):
    IN_PROCESS = "in_process"
    POSTGRES = "postgres"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Later files win; real environment variables always win over files.
        env_file=(REPO_ROOT / ".env", API_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Environment = Environment.DEVELOPMENT
    app_name: str = "FitTrack AI"
    app_base_url: str = "http://localhost:3000"
    api_base_url: str = "http://localhost:8000"
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://fittrack:fittrack@localhost:5432/fittrack"
    test_database_url: str = "postgresql+asyncpg://fittrack:fittrack@localhost:5432/fittrack_test"
    db_pool_size: int = 10
    db_max_overflow: int = 10

    jwt_secret: str = "change-me"  # noqa: S105 - placeholder; rejected in production
    jwt_issuer: str = "fittrack-api"
    jwt_audience: str = "fittrack-web"
    access_token_ttl_min: int = 15
    refresh_token_ttl_days: int = 30
    session_absolute_ttl_days: int = 90
    email_verify_token_ttl_hours: int = 24
    password_reset_token_ttl_min: int = 30
    account_deletion_grace_days: int = 14
    cookie_secure: bool = False
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )

    rate_limit_enabled: bool = True
    rate_limit_storage_uri: str = "async+memory://"

    storage_provider: StorageProvider = StorageProvider.LOCAL
    storage_local_dir: str = str(API_DIR / "var" / "storage")
    s3_endpoint_url: str = ""
    s3_region: str = "auto"
    s3_bucket_private: str = "fittrack-private"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    upload_max_bytes: int = 10 * 1024 * 1024

    email_provider: EmailProvider = EmailProvider.CONSOLE
    email_from: str = "FitTrack AI <no-reply@example.com>"
    email_api_key: str = ""
    smtp_host: str = "localhost"
    smtp_port: int = 1025

    # AI. "mock" runs the whole pipeline with simulated model output and says so in the UI.
    ai_vision_provider: AIProvider = AIProvider.MOCK
    ai_llm_provider: AIProvider = AIProvider.MOCK
    anthropic_api_key: str = ""
    # Only for API keys that aren't scoped to a workspace (the API then asks for this header).
    anthropic_workspace_id: str = ""
    ai_vision_model: str = "claude-opus-5"
    ai_coach_model: str = "claude-opus-5"
    # Food recognition is a perception task; "medium" keeps a scan well inside its timeout.
    ai_vision_effort: str = "medium"
    ai_coach_effort: str = "high"
    ai_vision_timeout_s: float = 30
    ai_coach_turn_timeout_s: float = 60
    ai_scan_daily_limit: int = 30
    ai_coach_daily_limit: int = 60
    scan_retention_days: int = 30

    # Background jobs. Production uses Postgres rows run by `python -m app.worker`.
    job_queue: JobQueueKind = JobQueueKind.IN_PROCESS
    worker_concurrency: int = 4
    worker_poll_seconds: float = 2.0
    job_timeout_seconds: int = 300
    # Optional error reporting (Sentry). Empty disables it.
    sentry_dsn: str = ""
    sentry_traces_sample_rate: float = 0.0

    # Payments. "mock" simulates Razorpay (signed checkout and webhooks) and is refused in
    # production. Secrets come from the environment only.
    payment_provider: PaymentProvider = PaymentProvider.MOCK
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    razorpay_api_base: str = "https://api.razorpay.com/v1"
    mock_payment_secret: str = "mock-payment-secret-for-development-only"  # noqa: S105

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        # Comma-separated in env files: CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("database_url", "test_database_url", mode="before")
    @classmethod
    def _asyncpg_driver(cls, value: object) -> object:
        # Hosts hand out postgres:// or postgresql:// URLs; the app needs the asyncpg driver.
        if isinstance(value, str):
            for prefix in ("postgres://", "postgresql://"):
                if value.startswith(prefix):
                    return "postgresql+asyncpg://" + value.removeprefix(prefix)
        return value

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> "Settings":
        if self.app_env is Environment.PRODUCTION:
            if self.jwt_secret.lower() in _PLACEHOLDER_SECRETS or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be a random value of at least 32 characters")
            if self.email_provider in (EmailProvider.CONSOLE, EmailProvider.MEMORY):
                raise ValueError("A real EMAIL_PROVIDER is required in production")
            self.cookie_secure = True
            if self.payment_provider is PaymentProvider.MOCK:
                raise ValueError("PAYMENT_PROVIDER=mock is not allowed in production")
            if self.storage_provider is not StorageProvider.S3:
                # The API and the worker run on separate machines; local disks aren't shared.
                raise ValueError("STORAGE_PROVIDER=s3 is required in production")
            if self.job_queue is not JobQueueKind.POSTGRES:
                # In-process jobs are lost on restart and never run the scheduled tasks.
                raise ValueError(
                    "JOB_QUEUE=postgres (with a worker running) is required in production"
                )
        if self.payment_provider is PaymentProvider.RAZORPAY and not (
            self.razorpay_key_id and self.razorpay_key_secret and self.razorpay_webhook_secret
        ):
            raise ValueError(
                "RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET and RAZORPAY_WEBHOOK_SECRET are required "
                "when PAYMENT_PROVIDER=razorpay"
            )
        uses_anthropic = AIProvider.ANTHROPIC in (self.ai_vision_provider, self.ai_llm_provider)
        if uses_anthropic and not self.anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY is required when an AI provider is 'anthropic'")
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env is Environment.PRODUCTION

    @property
    def effective_database_url(self) -> str:
        return self.test_database_url if self.app_env is Environment.TEST else self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
