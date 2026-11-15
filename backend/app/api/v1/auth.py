"""
Authentication API routes.

POST /auth/register  — Create user + organisation
POST /auth/login     — Get token pair
POST /auth/refresh   — Rotate refresh token and get new token pair
POST /auth/logout    — Revoke refresh-token session(s)
GET  /auth/me        — Current user profile + org context
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_active_user, get_current_org_membership
from app.core.database import get_db
from app.models.organisation_member import OrganisationMember
from app.models.user import User
from app.schemas.auth import (
    CurrentUserResponse,
    LogoutRequest,
    TokenRefreshRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.schemas.common import MessageResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(
    body: UserRegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Register a new user and create their organisation."""
    return await auth_service.register_user(
        db,
        email=body.email,
        password=body.password,
        full_name=body.full_name,
        organisation_name=body.organisation_name,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    body: UserLoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticate and receive a JWT token pair."""
    return await auth_service.login_user(
        db,
        email=body.email,
        password=body.password,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    body: TokenRefreshRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Exchange a valid refresh token for a rotated token pair."""
    return await auth_service.refresh_tokens(
        db,
        refresh_token=body.refresh_token,
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(
    body: LogoutRequest,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Revoke the supplied refresh-token session (or all active sessions for the user)."""
    await auth_service.logout_user(
        db,
        refresh_token=body.refresh_token,
        revoke_all_sessions=body.revoke_all_sessions,
    )
    return MessageResponse(message="Logged out successfully.")


@router.get("/me", response_model=CurrentUserResponse)
async def get_me(
    user: User = Depends(get_current_active_user),
    membership: OrganisationMember = Depends(get_current_org_membership),
) -> CurrentUserResponse:
    """Return the current user's profile and organisation context."""
    return CurrentUserResponse(
        user=UserResponse.model_validate(user),
        organisation_id=membership.organisation_id,
        organisation_name=membership.organisation.name,
        role=membership.role.value,
    )
