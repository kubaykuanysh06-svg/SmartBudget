"""Application settings loaded from environment / .env file."""

from __future__ import annotations

from typing import Literal
from urllib.parse import urlsplit

from pydantic import EmailStr, Field, SecretStr, TypeAdapter, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRETS = {
    "",
    "change-me",
    "change-me-to-a-random-string",
    "secret",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    # ── Database ──────────────────────────────────────────
    DATABASE_URL: str = (
        "postgresql+asyncpg://smartbudget:smartbudget@localhost:5432/smartbudget"
    )

    # ── Redis ─────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"

    # ── Auth / JWT ────────────────────────────────────────
    SECRET_KEY: str = "change-me-to-a-random-string"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    PASSWORD_RESET_BASE_URL: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = Field(587, ge=1, le=65535)
    SMTP_SECURITY: Literal["starttls", "ssl"] = "starttls"
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: SecretStr = SecretStr("")
    SMTP_FROM_EMAIL: str = ""

    # ── Gemini AI ─────────────────────────────────────────
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    # ── CORS ──────────────────────────────────────────────
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
    ]

    # ── App ───────────────────────────────────────────────
    APP_ENV: str = "development"
    DEBUG: bool = True

    @model_validator(mode="after")
    def _validate_production_secret(self) -> Settings:
        secret = self.SECRET_KEY.strip()
        if not self.DEBUG and (secret in _INSECURE_SECRETS or len(secret) < 32):
            raise ValueError(
                "SECRET_KEY must be a strong random string (>= 32 chars) when DEBUG is false"
            )
        if self.PASSWORD_RESET_BASE_URL:
            origin = urlsplit(self.PASSWORD_RESET_BASE_URL)
            if (origin.scheme != "https" or not origin.hostname or origin.username is not None
                    or origin.path not in ("", "/") or origin.query or origin.fragment
                    or any(char.isspace() for char in self.PASSWORD_RESET_BASE_URL)):
                raise ValueError("PASSWORD_RESET_BASE_URL must be an HTTPS origin")
            _ = origin.port
        if self.SMTP_HOST:
            if not self.PASSWORD_RESET_BASE_URL or not self.SMTP_FROM_EMAIL:
                raise ValueError("SMTP requires PASSWORD_RESET_BASE_URL and SMTP_FROM_EMAIL")
            TypeAdapter(EmailStr).validate_python(self.SMTP_FROM_EMAIL)
            if bool(self.SMTP_USERNAME) != bool(self.SMTP_PASSWORD.get_secret_value()):
                raise ValueError("Set both SMTP_USERNAME and SMTP_PASSWORD, or leave both empty")
        return self


settings = Settings()
