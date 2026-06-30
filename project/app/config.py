"""Application configuration using pydantic-settings."""

from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Database
    database_url: str = Field(
        default="postgresql+asyncpg://freshlead:freshlead@localhost:5432/freshlead",
        alias="DATABASE_URL",
    )

    # Redis
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        alias="REDIS_URL",
    )

    # Security
    secret_key: str = Field(
        default="change-me-in-production",
        alias="SECRET_KEY",
    )
    access_token_expire_minutes: int = Field(
        default=15,
        alias="ACCESS_TOKEN_EXPIRE_MINUTES",
    )
    refresh_token_expire_days: int = Field(
        default=7,
        alias="REFRESH_TOKEN_EXPIRE_DAYS",
    )

    # Stripe
    stripe_secret_key: str = Field(
        default="",
        alias="STRIPE_SECRET_KEY",
    )
    stripe_webhook_secret: str = Field(
        default="",
        alias="STRIPE_WEBHOOK_SECRET",
    )
    stripe_publishable_key: str = Field(
        default="",
        alias="STRIPE_PUBLISHABLE_KEY",
    )

    # Application
    app_name: str = Field(default="FreshLead API", alias="APP_NAME")
    debug: bool = Field(default=False, alias="DEBUG")
    frontend_url: str = Field(default="https://freshlead.dev", alias="FRONTEND_URL")

    # Email / SMTP
    smtp_host: str = Field(default="", alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_user: str = Field(default="", alias="SMTP_USER")
    smtp_password: str = Field(default="", alias="SMTP_PASSWORD")
    smtp_tls: bool = Field(default=True, alias="SMTP_TLS")
    email_from: str = Field(
        default="FreshLead <noreply@freshlead.dev>",
        alias="EMAIL_FROM",
    )

    @property
    def email_enabled(self) -> bool:
        """True when SMTP is sufficiently configured to send emails."""
        return bool(self.smtp_host and self.smtp_user and self.smtp_password)

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"


settings = Settings()
