"""Authentication, user profile, settings, and model registry schemas."""

from __future__ import annotations

from datetime import datetime
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def _validate_email_address(value: str) -> str:
    cleaned = value.strip().lower()
    if len(cleaned) > 255 or not _EMAIL_RE.match(cleaned):
        raise ValueError("Please provide a valid email address.")
    return cleaned


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email_address(v)

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        if not any(c.isupper() for c in v):
            raise ValueError("Password must include at least one uppercase letter.")
        if not any(c.islower() for c in v):
            raise ValueError("Password must include at least one lowercase letter.")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must include at least one digit.")
        return v

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return v.strip()


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email_address(v)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class UserSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    preferred_model: str | None = None
    default_audience: str
    default_tone: str
    default_purpose: str
    default_complexity: str
    default_word_count: int
    default_instructions: str
    updated_at: datetime


class UserSettingsUpdate(BaseModel):
    preferred_model: str | None = Field(default=None, max_length=120)
    default_audience: str | None = Field(default=None, min_length=2, max_length=200)
    default_tone: str | None = Field(default=None, min_length=2, max_length=120)
    default_purpose: str | None = Field(default=None, min_length=2, max_length=120)
    default_complexity: str | None = Field(default=None, min_length=2, max_length=60)
    default_word_count: int | None = Field(default=None, ge=400, le=6000)
    default_instructions: str | None = Field(default=None, max_length=2000)


class ModelInfoResponse(BaseModel):
    id: str
    display_name: str
    max_context_tokens: int
    max_output_tokens: int
    preferred_temperature: float
    enabled: bool
    is_default: bool = False
    description: str = ""
