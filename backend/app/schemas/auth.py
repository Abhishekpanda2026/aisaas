"""
Authentication-related request and response schemas.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ── Requests ─────────────────────────────────────────────────────────


class UserRegisterRequest(BaseModel):
    """Registration request — creates user + organisation (owner role)."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)
    organisation_name: str = Field(min_length=1, max_length=255)


class UserLoginRequest(BaseModel):
    """Login with email and password."""

    email: EmailStr
    password: str


class TokenRefreshRequest(BaseModel):
    """Refresh an expired access token."""

    refresh_token: str = Field(min_length=1)


class LogoutRequest(BaseModel):
    """Revoke the current refresh-token session or all user sessions."""

    refresh_token: str = Field(min_length=1)
    revoke_all_sessions: bool = False


# ── Responses ────────────────────────────────────────────────────────


class TokenResponse(BaseModel):
    """JWT token pair returned on login or registration."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    """Public user profile."""

    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CurrentUserResponse(BaseModel):
    """The /auth/me response — user info plus current organisation context."""

    user: UserResponse
    organisation_id: uuid.UUID
    organisation_name: str
    role: str
