"""Reusable FastAPI dependencies for auth, resource ownership, and generation quotas."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, RateLimitError, UnauthorizedError
from app.core.security import decode_token
from app.db.session import get_db
from app.models import BlogProject, GenerationTask, User

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate Bearer JWT access token and return the active User."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing or invalid Authorization header.")

    payload = decode_token(credentials.credentials, expected_type="access")
    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedError("Invalid authentication token payload.")

    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        raise UnauthorizedError("User account not found or deactivated.")
    return user


def get_owned_blog(
    blog_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BlogProject:
    """Fetch a BlogProject and strictly enforce ownership."""
    blog = (
        db.query(BlogProject)
        .filter(BlogProject.id == blog_id, BlogProject.user_id == current_user.id)
        .first()
    )
    if blog is None:
        raise NotFoundError("Blog project not found.")
    return blog


def check_daily_generation_quota(user: User, db: Session) -> None:
    """Enforce per-user daily blog generation quota."""
    settings = get_settings()
    if settings.environment == "test":
        return
    since = datetime.now(timezone.utc) - timedelta(days=1)
    count = (
        db.query(GenerationTask)
        .filter(GenerationTask.user_id == user.id, GenerationTask.created_at >= since)
        .count()
    )
    if count >= settings.generations_per_user_per_day:
        raise RateLimitError(
            f"Daily generation limit reached ({settings.generations_per_user_per_day}/day). Please try again tomorrow."
        )


def ensure_groq_available() -> None:
    """Guard live AI endpoints when Groq API key is missing in non-test environments."""
    settings = get_settings()
    if settings.environment != "test" and not settings.groq_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GROQ_API_KEY is not configured on the server.",
        )
