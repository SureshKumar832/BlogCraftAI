"""User settings and available Groq model registry endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.db.session import get_db
from app.models import User, UserSettings
from app.schemas.auth import ModelInfoResponse, UserSettingsResponse, UserSettingsUpdate
from app.services.model_registry import model_registry

router = APIRouter(prefix="/api", tags=["Settings"])


@router.get("/models", response_model=list[ModelInfoResponse])
async def list_models(
    _current_user: User = Depends(get_current_user),
) -> list[ModelInfoResponse]:
    """Return enabled Groq models and their context/output limits (never exposes API keys)."""
    settings = get_settings()
    return [
        ModelInfoResponse(
            id=m.id,
            display_name=m.display_name,
            max_context_tokens=m.max_context_tokens,
            max_output_tokens=m.max_output_tokens,
            preferred_temperature=m.preferred_temperature,
            enabled=m.enabled,
            is_default=(m.id == settings.groq_model),
            description=m.description,
        )
        for m in model_registry.list_enabled()
    ]


@router.get("/settings", response_model=UserSettingsResponse)
async def get_settings_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserSettingsResponse:
    """Retrieve authenticated user's default writing preferences."""
    record = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    if record is None:
        record = UserSettings(user_id=current_user.id)
        db.add(record)
        db.commit()
        db.refresh(record)
    return UserSettingsResponse.model_validate(record)


@router.patch("/settings", response_model=UserSettingsResponse)
async def update_settings_route(
    payload: UserSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserSettingsResponse:
    """Update authenticated user's default preferences and permitted Groq model selection."""
    record = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    if record is None:
        record = UserSettings(user_id=current_user.id)
        db.add(record)

    if payload.preferred_model is not None:
        cleaned = payload.preferred_model.strip()
        if cleaned and not model_registry.is_valid_and_enabled(cleaned):
            raise AppError(f"Model '{cleaned}' is not enabled on this server.", status_code=400)
        record.preferred_model = cleaned or None

    if payload.default_audience is not None:
        record.default_audience = payload.default_audience.strip()
    if payload.default_tone is not None:
        record.default_tone = payload.default_tone.strip()
    if payload.default_purpose is not None:
        record.default_purpose = payload.default_purpose.strip()
    if payload.default_complexity is not None:
        record.default_complexity = payload.default_complexity.strip()
    if payload.default_word_count is not None:
        record.default_word_count = payload.default_word_count
    if payload.default_instructions is not None:
        record.default_instructions = payload.default_instructions.strip()

    db.add(record)
    db.commit()
    db.refresh(record)
    return UserSettingsResponse.model_validate(record)
