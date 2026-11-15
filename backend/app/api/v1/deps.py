"""
FastAPI dependencies for authentication and tenant context.
These are injected into route handlers via Depends().
"""

import uuid

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_token
from app.models.organisation_member import OrganisationMember, OrgRole
from app.models.user import User
from app.services import auth_service, organisation_service

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Decode the JWT access token and return the authenticated user.
    Raises 401 on any token or user lookup failure.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise credentials_exception
        user_id_str = payload.get("sub")
        if not isinstance(user_id_str, str) or not user_id_str:
            raise credentials_exception
        user_id = uuid.UUID(user_id_str)
    except (JWTError, ValueError, TypeError):
        raise credentials_exception

    user = await auth_service.get_user_by_id(db, user_id)
    if user is None:
        raise credentials_exception

    return user


async def get_current_active_user(
    user: User = Depends(get_current_user),
) -> User:
    """Ensure the authenticated user is active."""
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )
    return user


async def get_current_org_membership(
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    x_organisation_id: uuid.UUID | None = Header(
        default=None, alias="X-Organisation-Id"
    ),
) -> OrganisationMember:
    """
    Resolve the current user's organisation membership.
    This is the primary tenant-context dependency — every org-scoped
    route should depend on this to get the verified org_id.
    If X-Organisation-Id header is passed, verifies the user belongs to that org.
    """
    membership = await organisation_service.get_user_membership(
        db, user.id, org_id=x_organisation_id
    )
    if membership is None:
        detail = (
            "You are not a member of this organisation."
            if x_organisation_id is not None
            else "You are not a member of any organisation."
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail,
        )
    return membership


def require_role(*roles: OrgRole):
    """
    Dependency factory that checks the user's role within their organisation.

    Usage::

        @router.patch("/current")
        async def update_org(
            membership = Depends(require_role(OrgRole.OWNER, OrgRole.ADMIN)),
        ):
            ...
    """

    async def _check(
        membership: OrganisationMember = Depends(get_current_org_membership),
    ) -> OrganisationMember:
        if membership.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return membership

    return _check
