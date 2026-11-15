"""
Authentication service — registration, login, persistent refresh-token
rotation with replay detection, and logout/session revocation.
All business logic lives here; route handlers stay thin.
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
    verify_token_hash,
)
from app.models.base import _utc_now
from app.models.organisation import Organisation
from app.models.organisation_member import OrganisationMember, OrgRole
from app.models.refresh_token_session import RefreshTokenSession
from app.models.user import User
from app.schemas.auth import TokenResponse
from app.utils.exceptions import ConflictError, UnauthorizedError

logger = logging.getLogger("app.services.auth")


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_refresh_claims(
    refresh_token: str,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """Decode and validate required claims on a refresh JWT."""
    try:
        payload = decode_token(refresh_token)
    except Exception:
        raise UnauthorizedError("Invalid or expired refresh token.")

    if payload.get("type") != "refresh":
        raise UnauthorizedError("Invalid token type.")

    sub_raw = payload.get("sub")
    jti_raw = payload.get("jti")
    fam_raw = payload.get("fam")
    if (
        not isinstance(sub_raw, str)
        or not isinstance(jti_raw, str)
        or not isinstance(fam_raw, str)
    ):
        raise UnauthorizedError("Invalid token payload.")

    try:
        return uuid.UUID(sub_raw), uuid.UUID(jti_raw), uuid.UUID(fam_raw)
    except ValueError:
        raise UnauthorizedError("Invalid token payload.")


async def _issue_token_pair(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    family_id: uuid.UUID | None = None,
) -> tuple[TokenResponse, RefreshTokenSession]:
    """Issue a new access + refresh token pair and persist the refresh session."""
    session_id = uuid.uuid4()
    resolved_family_id = family_id or uuid.uuid4()
    expires_at = _utc_now() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    access_token = create_access_token(subject=str(user_id))
    refresh_token = create_refresh_token(
        subject=str(user_id),
        jti=str(session_id),
        family_id=str(resolved_family_id),
        expires_at=expires_at,
    )

    session_row = RefreshTokenSession(
        id=session_id,
        user_id=user_id,
        family_id=resolved_family_id,
        token_hash=hash_token(refresh_token),
        expires_at=expires_at,
    )
    db.add(session_row)
    await db.flush()

    return (
        TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
        ),
        session_row,
    )


async def register_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    full_name: str,
    organisation_name: str,
) -> TokenResponse:
    """
    Register a new user, create their organisation, and assign owner role.
    Returns a JWT token pair bound to a persistent refresh session.
    """
    result = await db.execute(select(User).where(User.email == email))
    if result.scalar_one_or_none() is not None:
        raise ConflictError("A user with this email already exists.")

    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
    )
    db.add(user)

    org = Organisation(name=organisation_name)
    db.add(org)

    await db.flush()

    membership = OrganisationMember(
        organisation_id=org.id,
        user_id=user.id,
        role=OrgRole.OWNER,
    )
    db.add(membership)
    await db.flush()

    tokens, _ = await _issue_token_pair(db, user_id=user.id)
    return tokens


async def login_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
) -> TokenResponse:
    """
    Authenticate a user by email and password.
    Returns a JWT token pair bound to a new refresh session family.
    """
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(password, user.password_hash):
        raise UnauthorizedError("Incorrect email or password.")

    if not user.is_active:
        raise UnauthorizedError("This account has been deactivated.")

    tokens, _ = await _issue_token_pair(db, user_id=user.id)
    return tokens


async def refresh_tokens(
    db: AsyncSession,
    *,
    refresh_token: str,
) -> TokenResponse:
    """
    Validate a persistent refresh token, rotate it cleanly, and revoke the
    entire token family if token replay is detected.
    """
    user_uuid, jti_uuid, fam_uuid = _parse_refresh_claims(refresh_token)
    now = _utc_now()

    result = await db.execute(
        select(RefreshTokenSession)
        .where(RefreshTokenSession.id == jti_uuid)
        .with_for_update()
    )
    session_row = result.scalar_one_or_none()

    if (
        session_row is None
        or session_row.user_id != user_uuid
        or session_row.family_id != fam_uuid
        or not verify_token_hash(refresh_token, session_row.token_hash)
    ):
        raise UnauthorizedError("Invalid or unrecognized refresh token.")

    if session_row.replaced_by_id is not None or session_row.revoked_reason == "rotated":
        # Reuse of an already-rotated token signals possible theft: revoke whole family.
        await db.execute(
            update(RefreshTokenSession)
            .where(
                RefreshTokenSession.family_id == session_row.family_id,
                RefreshTokenSession.revoked_at.is_(None),
            )
            .values(revoked_at=now, revoked_reason="replay_detected")
        )
        # Commit explicitly so get_db() rollback on exception does not undo revocation.
        await db.commit()
        logger.warning(
            "Refresh token replay detected; revoked token family=%s user_id=%s",
            session_row.family_id,
            session_row.user_id,
        )
        raise UnauthorizedError("Refresh token reuse detected; session revoked.")

    if session_row.revoked_at is not None:
        raise UnauthorizedError("Refresh token has been revoked.")

    if _as_utc(session_row.expires_at) <= now:
        session_row.revoked_at = now
        session_row.revoked_reason = "expired"
        db.add(session_row)
        await db.commit()
        raise UnauthorizedError("Refresh token has expired.")

    user_result = await db.execute(select(User).where(User.id == user_uuid))
    user = user_result.scalar_one_or_none()
    if user is None or not user.is_active:
        session_row.revoked_at = now
        session_row.revoked_reason = "user_inactive"
        db.add(session_row)
        await db.commit()
        raise UnauthorizedError("User not found or deactivated.")

    new_tokens, child_session = await _issue_token_pair(
        db,
        user_id=user.id,
        family_id=session_row.family_id,
    )
    session_row.revoked_at = now
    session_row.revoked_reason = "rotated"
    session_row.replaced_by_id = child_session.id
    db.add(session_row)
    await db.flush()

    return new_tokens


async def logout_user(
    db: AsyncSession,
    *,
    refresh_token: str,
    revoke_all_sessions: bool = False,
) -> None:
    """Revoke the refresh-token family (or all user refresh sessions)."""
    user_uuid, jti_uuid, fam_uuid = _parse_refresh_claims(refresh_token)
    now = _utc_now()

    result = await db.execute(
        select(RefreshTokenSession).where(RefreshTokenSession.id == jti_uuid)
    )
    session_row = result.scalar_one_or_none()
    if (
        session_row is None
        or session_row.user_id != user_uuid
        or session_row.family_id != fam_uuid
        or not verify_token_hash(refresh_token, session_row.token_hash)
    ):
        raise UnauthorizedError("Invalid or unrecognized refresh token.")

    if revoke_all_sessions:
        await db.execute(
            update(RefreshTokenSession)
            .where(
                RefreshTokenSession.user_id == user_uuid,
                RefreshTokenSession.revoked_at.is_(None),
            )
            .values(revoked_at=now, revoked_reason="logout_all")
        )
    else:
        await db.execute(
            update(RefreshTokenSession)
            .where(
                RefreshTokenSession.family_id == session_row.family_id,
                RefreshTokenSession.revoked_at.is_(None),
            )
            .values(revoked_at=now, revoked_reason="logout")
        )
    await db.flush()


async def get_user_by_id(
    db: AsyncSession,
    user_id: uuid.UUID,
) -> User | None:
    """Fetch a user by their UUID. Returns None if not found."""
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()
