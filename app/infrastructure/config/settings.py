"""Typed, validated configuration parsed once at the bootstrap boundary."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEVELOPMENT_JWT_SECRET = "dev-only-secret-do-not-use-in-production-0001"
MIN_JWT_SECRET_LENGTH = 32


class ConfigurationError(RuntimeError):
    """Invalid or unsafe configuration; startup must stop."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=None, extra="ignore", case_sensitive=False
    )

    port: int = Field(default=3000, ge=1, le=65535)
    node_env: Literal["development", "test", "production"] = "development"

    database_url: str | None = None
    redis_url: str | None = None
    kafka_brokers: str = ""
    kafka_client_id: str = "ecommerce-backend"
    kafka_consumer_group: str = "ecommerce-order-events"

    jwt_secret: str | None = None
    jwt_issuer: str = "ecommerce-backend"
    jwt_audience: str = "ecommerce-api"
    access_token_ttl_seconds: int = Field(default=900, ge=60, le=86_400)

    bootstrap_admin_emails: str = ""

    rate_limit_max: int = Field(default=120, ge=1)
    rate_limit_window_seconds: int = Field(default=60, ge=1)
    auth_rate_limit_max: int = Field(default=10, ge=1)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1)

    outbox_poll_interval_ms: int = Field(default=1000, ge=100)

    log_level: str = "INFO"
    log_json: bool = True

    otel_enabled: bool = False
    otel_service_name: str = "ecommerce-backend"
    otel_exporter_otlp_endpoint: str | None = None

    cors_origins: str = ""

    @field_validator(
        "database_url",
        "redis_url",
        "jwt_secret",
        "otel_exporter_otlp_endpoint",
        mode="before",
    )
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None

        return value

    @field_validator("jwt_secret")
    @classmethod
    def _secret_length(cls, value: str | None) -> str | None:
        if value is not None and len(value) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(
                f"JWT_SECRET must be at least {MIN_JWT_SECRET_LENGTH} characters"
            )

        return value

    @field_validator("log_level")
    @classmethod
    def _log_level(cls, value: str) -> str:
        normalised = value.strip().upper()

        if normalised not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("LOG_LEVEL is not a valid logging level")

        return normalised

    @model_validator(mode="after")
    def _production_safety(self) -> Settings:
        if self.node_env == "production" and self.jwt_secret is None:
            raise ValueError("JWT_SECRET is required in production")

        if self.node_env == "production" and any(
            "localhost" in broker or "127.0.0.1" in broker
            for broker in self.kafka_broker_list
        ):
            raise ValueError("KAFKA_BROKERS must not point at localhost in production")

        return self

    @property
    def is_production(self) -> bool:
        return self.node_env == "production"

    @property
    def database_configured(self) -> bool:
        return self.database_url is not None

    @property
    def redis_configured(self) -> bool:
        return self.redis_url is not None

    @property
    def kafka_configured(self) -> bool:
        return bool(self.kafka_broker_list)

    @property
    def kafka_broker_list(self) -> tuple[str, ...]:
        return tuple(
            broker.strip() for broker in self.kafka_brokers.split(",") if broker.strip()
        )

    @property
    def admin_emails(self) -> tuple[str, ...]:
        return tuple(
            email.strip().lower()
            for email in self.bootstrap_admin_emails.split(",")
            if email.strip()
        )

    @property
    def allowed_origins(self) -> tuple[str, ...]:
        return tuple(
            origin.strip() for origin in self.cors_origins.split(",") if origin.strip()
        )

    @property
    def signing_secret(self) -> str:
        return self.jwt_secret or DEVELOPMENT_JWT_SECRET

    @property
    def uses_development_secret(self) -> bool:
        return self.jwt_secret is None

    @property
    def outbox_poll_interval_seconds(self) -> float:
        return self.outbox_poll_interval_ms / 1000


def load_settings() -> Settings:
    """Fail fast: an invalid environment must never serve traffic."""
    try:
        return Settings()
    except ValidationError as exc:
        raise ConfigurationError(
            "Invalid configuration:\n" + _summarise_errors(exc)
        ) from exc


def _summarise_errors(exc: ValidationError) -> str:
    return "\n".join(
        f"- {'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
        for error in exc.errors()
    )
