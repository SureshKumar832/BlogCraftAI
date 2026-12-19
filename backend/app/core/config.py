"""Centralized application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings validated via Pydantic v2."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "BlogCraft AI"
    app_version: str = "1.0.0"
    environment: Literal["development", "staging", "production", "test"] = "development"
    log_level: str = "INFO"
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database
    database_url: str = "sqlite:///./blogcraft.db"

    # Auth & Security
    jwt_secret_key: str = Field(
        default="dev-insecure-secret-change-in-production-at-least-32-chars",
        min_length=16,
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=60, ge=5, le=1440)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)

    # Groq LLM
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_max_context_tokens: int = Field(default=0, ge=0)
    groq_max_output_tokens: int = Field(default=0, ge=0)
    groq_temperature: float = Field(default=0.6, ge=0.0, le=1.5)
    groq_timeout_seconds: float = Field(default=90.0, ge=5.0, le=300.0)
    groq_max_retries: int = Field(default=4, ge=0, le=10)

    # External research (optional)
    search_provider: Literal["none", "tavily", "serper"] = "none"
    search_api_key: str = ""

    # Pipeline & Limits
    generation_executor: Literal["inline", "worker", "rq"] = "inline"
    redis_url: str = ""
    quality_score_threshold: int = Field(default=75, ge=0, le=100)
    max_revision_attempts: int = Field(default=2, ge=0, le=5)
    rate_limit_requests_per_minute: int = Field(default=120, ge=10, le=10000)
    generations_per_user_per_day: int = Field(default=25, ge=1, le=1000)
    max_upload_size_mb: int = Field(default=10, ge=1, le=50)
    upload_dir: str = "./uploads"

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Normalize managed Postgres URLs (e.g. Render postgres://) for psycopg3."""
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        if cleaned.startswith("postgres://"):
            return "postgresql+psycopg://" + cleaned[len("postgres://"):]
        if cleaned.startswith("postgresql://") and "+psycopg" not in cleaned and "+asyncpg" not in cleaned:
            return "postgresql+psycopg://" + cleaned[len("postgresql://"):]
        return cleaned

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        origins = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        if self.frontend_url:
            fu = self.frontend_url.strip().rstrip("/")
            if fu and fu not in origins:
                origins.append(fu)
        return origins

    @property
    def is_production(self) -> bool:
        """Return True when running in production environment."""
        return self.environment == "production"

    @property
    def max_upload_bytes(self) -> int:
        """Return max upload size in bytes."""
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def upload_path(self) -> Path:
        """Ensure and return upload directory Path."""
        path = Path(self.upload_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def groq_configured(self) -> bool:
        """Return True when a non-empty Groq API key is configured."""
        return bool(self.groq_api_key and self.groq_api_key.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton Settings instance."""
    return Settings()
