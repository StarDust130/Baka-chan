from typing import Literal, Self

from pydantic import AliasChoices, AnyHttpUrl, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "production", "test"] = "development"
    database_url: SecretStr | None = None
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=0, ge=0, le=50)
    db_pool_timeout_seconds: int = Field(default=5, ge=1, le=60)
    db_pool_recycle_seconds: int = Field(default=300, ge=30, le=3600)
    db_connect_timeout_seconds: int = Field(default=5, ge=2, le=60)
    db_pre_ping_idle_seconds: int = Field(default=30, ge=0, le=3600)
    db_readiness_timeout_seconds: int = Field(default=15, ge=1, le=120)
    db_statement_timeout_ms: int = Field(default=10_000, ge=100, le=120_000)
    db_lock_timeout_ms: int = Field(default=3_000, ge=100, le=120_000)

    def postgres_url(self) -> URL | None:
        if self.database_url is None:
            return None
        try:
            url = make_url(self.database_url.get_secret_value())
        except (ArgumentError, ValueError):
            raise ValueError(
                "DATABASE_URL must be a PostgreSQL connection URI"
            ) from None
        if url.get_backend_name() != "postgresql" or not url.host or not url.database:
            raise ValueError(
                "DATABASE_URL must identify a PostgreSQL host and database"
            )
        return url.set(drivername="postgresql+psycopg")

    @model_validator(mode="after")
    def validate_database(self) -> Self:
        url = self.postgres_url()
        if self.db_lock_timeout_ms > self.db_statement_timeout_ms:
            raise ValueError("DB_LOCK_TIMEOUT_MS cannot exceed DB_STATEMENT_TIMEOUT_MS")
        if self.app_env == "production" and (
            url is None or url.query.get("sslmode") not in ("verify-ca", "verify-full")
        ):
            raise ValueError(
                "Production DATABASE_URL requires sslmode=verify-ca or verify-full"
            )
        return self


class Settings(DatabaseSettings):
    empiriolabs_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("empiriolabs_api_key", "EMPIRIO_API_KEY"),
    )
    empirio_model: str = "qwen3-8-omni-flash-realtime"
    empirio_voice: str = "Tina"
    embedding_provider: Literal["fastembed", "ollama", "lexical"] = "fastembed"
    embedding_model: str = Field(
        default="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        min_length=1,
        max_length=148,
    )
    embedding_model_path: str | None = None
    embedding_cache_dir: str | None = None
    embedding_min_similarity: float = Field(default=0.45, ge=0.0, le=1.0)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    clerk_secret_key: SecretStr | None = None
    clerk_issuer: AnyHttpUrl | None = None
    clerk_authorized_parties: list[AnyHttpUrl] = Field(default_factory=list)
    clerk_audience: str | None = None
    supabase_url: AnyHttpUrl | None = None
    supabase_storage_key: SecretStr | None = None
    allowed_origins: list[AnyHttpUrl] = Field(default_factory=list)
    exotel_enabled: bool = False
    exotel_max_concurrent_calls: int = Field(default=1, ge=1, le=1)
    exotel_max_call_duration_seconds: int = Field(default=300, ge=1, le=300)
    exotel_test_enabled: bool = False
    exotel_account_sid: SecretStr | None = None
    exotel_stream_username: SecretStr | None = None
    exotel_stream_password: SecretStr | None = None
    exotel_owner_user_id: str | None = Field(
        default=None, pattern=r"^user_[A-Za-z0-9_-]+$", max_length=256
    )
    exotel_owner_organization_id: str | None = Field(
        default=None, pattern=r"^org_[A-Za-z0-9_-]+$", max_length=128
    )
    exotel_consent_stream_password: SecretStr | None = None
    exotel_consent_disclosure_version: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_.-]{1,64}$"
    )
    exotel_recording_api_host: Literal[
        "api.exotel.com", "api.in.exotel.com", "api.sg.exotel.com"
    ] = "api.exotel.com"
    exotel_api_key: SecretStr | None = None
    exotel_api_token: SecretStr | None = None
    exotel_recording_host: str | None = Field(
        default=None,
        pattern=r"^(?:[a-z0-9-]+\.)?s3(?:[-.][a-z0-9-]+)?\.amazonaws\.com$",
        max_length=128,
    )
    exotel_sample_rate: int = Field(default=16000, ge=8000, le=24000)
    exotel_test_duration_seconds: int = Field(default=30, ge=1, le=30)
    voice_trace_synthetic_demo: bool = False
    max_agents_per_organization: int = Field(default=1, ge=1, le=1000)
    voice_max_connections: int = Field(default=8, ge=1, le=100)
    voice_max_inference_tokens: int = Field(default=300_000, ge=1, le=10_000_000)

    @model_validator(mode="after")
    def validate_connections(self) -> Self:
        if bool(self.exotel_owner_user_id) != bool(self.exotel_owner_organization_id):
            raise ValueError("Telephone history requires both Exotel owner identifiers")
        if (
            self.app_env == "production"
            and self.exotel_enabled
            and not self.exotel_owner_user_id
        ):
            raise ValueError(
                "Production telephone calls require an explicit Clerk owner binding"
            )
        if self.exotel_consent_stream_password is not None:
            if (
                not self.exotel_consent_stream_password.get_secret_value()
                or self.exotel_consent_stream_password == self.exotel_stream_password
                or not all(
                    (
                        self.exotel_owner_user_id,
                        self.exotel_consent_disclosure_version,
                        self.exotel_api_key,
                        self.exotel_api_token,
                        self.exotel_recording_host,
                        self.supabase_url,
                        self.supabase_storage_key,
                        self.database_url,
                    )
                )
            ):
                raise ValueError(
                    "The recorded Exotel branch requires distinct credentials, ownership, disclosure and private storage"
                )
        if self.exotel_sample_rate not in (8000, 16000, 24000):
            raise ValueError("EXOTEL_SAMPLE_RATE must be 8000, 16000 or 24000")
        if self.clerk_secret_key is not None and (
            not self.clerk_secret_key.get_secret_value().strip()
            or self.clerk_issuer is None
        ):
            raise ValueError("Clerk requires CLERK_SECRET_KEY and CLERK_ISSUER")
        if self.clerk_issuer and self.clerk_issuer.scheme != "https":
            raise ValueError("CLERK_ISSUER requires HTTPS")
        if (
            self.app_env == "production"
            and self.clerk_secret_key is not None
            and (
                not self.clerk_authorized_parties
                or any(
                    origin.scheme != "https" for origin in self.clerk_authorized_parties
                )
                or not self.clerk_secret_key.get_secret_value().startswith("sk_live_")
            )
        ):
            raise ValueError(
                "Production Clerk requires a live key and HTTPS authorized parties"
            )
        if (self.supabase_url is None) != (self.supabase_storage_key is None):
            raise ValueError(
                "Recordings require both SUPABASE_URL and SUPABASE_STORAGE_KEY"
            )
        if self.supabase_url and self.supabase_url.scheme != "https":
            raise ValueError("SUPABASE_URL requires HTTPS")
        for origin in [
            *self.allowed_origins,
            *self.clerk_authorized_parties,
            *([self.clerk_issuer] if self.clerk_issuer else []),
            *([self.supabase_url] if self.supabase_url else []),
        ]:
            if (
                origin.path not in ("", "/")
                or origin.query
                or origin.fragment
                or origin.username
                or origin.password
            ):
                raise ValueError(
                    "Configured origins must have no paths, query strings or credentials"
                )
        return self
