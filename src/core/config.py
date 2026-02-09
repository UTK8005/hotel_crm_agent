"""
Configuration management using Pydantic Settings.
Loads configuration from environment variables and .env files.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, PostgresDsn, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = Field(default="hotel-crm-agent")
    app_env: Literal["development", "staging", "production"] = Field(default="development")
    debug: bool = Field(default=False)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(default="INFO")

    # OpenRouter LLM
    openrouter_api_key: str = Field(default="")
    openrouter_base_url: str = Field(default="https://openrouter.ai/api/v1")
    default_model: str = Field(default="anthropic/claude-3.5-sonnet")

    # Database
    database_url: PostgresDsn = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/hotel_crm"
    )
    db_pool_size: int = Field(default=10)
    db_max_overflow: int = Field(default=20)

    # Redis
    redis_url: RedisDsn = Field(default="redis://localhost:6379/0")

    # Celery
    celery_broker_url: str = Field(default="redis://localhost:6379/1")
    celery_result_backend: str = Field(default="redis://localhost:6379/2")

    # Observability
    otel_exporter_otlp_endpoint: str = Field(default="http://localhost:4317")
    otel_service_name: str = Field(default="hotel-crm-agent")
    prometheus_port: int = Field(default=9090)

    # HITL Configuration
    hitl_approval_timeout_seconds: int = Field(default=3600)
    hitl_escalation_webhook_url: str = Field(default="")
    hitl_notification_email: str = Field(default="")

    # Guardrails
    max_tokens_per_request: int = Field(default=4096)
    max_actions_per_minute: int = Field(default=60)
    confidence_threshold: float = Field(default=0.7)
    pii_detection_enabled: bool = Field(default=True)

    # Integrations
    crm_api_base_url: str = Field(default="")
    crm_api_key: str = Field(default="")
    pms_api_base_url: str = Field(default="")
    pms_api_key: str = Field(default="")

    # Notifications
    sendgrid_api_key: str = Field(default="")
    sendgrid_from_email: str = Field(default="noreply@example.com")
    twilio_account_sid: str = Field(default="")
    twilio_auth_token: str = Field(default="")
    twilio_from_number: str = Field(default="")

    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.app_env == "production"

    @property
    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.app_env == "development"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Global settings instance
settings = get_settings()
