"""Authentication endpoints: register, login, refresh, logout, and current user."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.rate_limit import enforce_rate_limit
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.db.session import get_db
from app.models import User, UserSettings
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _issue_tokens(user: User) -> TokenResponse:
    settings = get_settings()
    access_token = create_token(user.id, token_type="access", extra_claims={"email": user.email})
    refresh_token = create_token(user.id, token_type="refresh")
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserResponse.model_validate(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Register a new user account with Argon2id password hashing."""
    enforce_rate_limit(request, limit=20, scope="auth_register")
    normalized_email = payload.email.lower().strip()

    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing is not None:
        raise ConflictError("An account with this email address already exists.", code="email_exists")

    user = User(
        name=payload.name.strip(),
        email=normalized_email,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()

    # Initialize default writing preferences
    db.add(UserSettings(user_id=user.id))
    db.commit()
    db.refresh(user)
    return _issue_tokens(user)


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate an existing user and return JWT access + refresh tokens."""
    enforce_rate_limit(request, limit=30, scope="auth_login")
    normalized_email = payload.email.lower().strip()

    user = db.query(User).filter(User.email == normalized_email).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise UnauthorizedError("Invalid email or password.", code="invalid_credentials")
    if not user.is_active:
        raise UnauthorizedError("This account has been deactivated.", code="account_disabled")

    return _issue_tokens(user)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_access_token(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Rotate and issue a fresh token pair from a valid refresh token."""
    decoded = decode_token(payload.refresh_token, expected_type="refresh")
    user_id = decoded.get("sub")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        raise UnauthorizedError("Invalid refresh token.")
    return _issue_tokens(user)


@router.post("/logout")
async def logout(current_user: User = Depends(get_current_user)) -> dict:
    """Logout endpoint (stateless JWT: clients discard tokens; server acknowledges cleanly)."""
    return {"success": True, "message": f"Signed out {current_user.email}."}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's profile."""
    return UserResponse.model_validate(current_user)
