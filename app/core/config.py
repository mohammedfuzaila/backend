"""Application configuration loaded strictly from environment variables."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(url: str) -> str:
    """Ensure PostgreSQL URLs use SQLAlchemy's psycopg (v3) driver."""
    trimmed = url.strip()
    if trimmed.startswith("postgres://"):
        return "postgresql+psycopg://" + trimmed[len("postgres://") :]
    if trimmed.startswith("postgresql://"):
        return "postgresql+psycopg://" + trimmed[len("postgresql://") :]
    return trimmed


class Settings(BaseSettings):
    """Runtime settings for FastAPI, DB, CORS, JWT, cache, and Brevo SMTP."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    SECRET_KEY: str = Field(..., min_length=1)
    DATABASE_URL: str = Field(default="")
    CORS_ORIGIN: str = Field(default="")
    CORS_ALLOWED_ORIGINS: str = Field(default="")
    FRONTEND_URL: str = Field(default="https://fuzailscript.netlify.app")
    DEBUG: bool = Field(default=False)

    ACCESS_TOKEN_EXPIRE_HOURS: int = Field(default=24)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7)
    PORTFOLIO_CACHE_TTL_SECONDS: int = Field(default=60)

    # Resend HTTPS API (preferred on Render; falls back to SMTP if RESEND_API_KEY is empty)
    RESEND_API_KEY: str = Field(default="")
    RESEND_FROM_EMAIL: str = Field(default="Portfolio Contact <onboarding@resend.dev>")

    # SMTP fallback settings (Brevo or Gmail App Password)
    EMAIL_HOST: str = Field(default="smtp-relay.brevo.com")
    EMAIL_PORT: int = Field(default=587)
    EMAIL_HOST_USER: str = Field(default="")
    EMAIL_HOST_PASSWORD: str = Field(default="")
    DEFAULT_FROM_EMAIL: str = Field(default="")
    RECIPIENT_EMAIL: str = Field(default="")
    EMAIL_TIMEOUT: int = Field(default=10)
    TESTING: bool = Field(default=False)

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("SECRET_KEY environment variable is required and cannot be empty.")
        return cleaned

    @property
    def sqlalchemy_database_url(self) -> str:
        raw = self.DATABASE_URL.strip()
        if not raw:
            if self.DEBUG or self.TESTING:
                return "sqlite+pysqlite:///./dev_portfolio.sqlite3"
            raise ValueError("DATABASE_URL environment variable is required when DEBUG is False.")
        return normalize_database_url(raw)

    @property
    def cors_origins_list(self) -> list[str]:
        raw = (self.CORS_ORIGIN or self.CORS_ALLOWED_ORIGINS).strip()
        if not raw:
            if self.TESTING or self.DEBUG:
                return ["http://localhost:5173", "http://127.0.0.1:5173"]
            raise ValueError("CORS_ORIGIN environment variable must be set (and never '*').")
        origins = [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]
        if not origins or "*" in origins:
            raise ValueError("CORS_ORIGIN must not contain '*' wildcard.")
        return origins

    @property
    def effective_from_email(self) -> str:
        return self.DEFAULT_FROM_EMAIL or self.EMAIL_HOST_USER


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance; raises ValidationError if required env vars are missing."""
    return Settings()
