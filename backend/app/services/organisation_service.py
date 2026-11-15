"""
Organisation service — org management, membership, tenant-scoped operations.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import hash_password
from app.models.organisation import Organisation
from app.models.organisation_member import OrganisationMember, OrgRole
from app.models.user import User
from app.utils.exceptions import ConflictError, ForbiddenError, NotFoundError


async def get_organisation(
    db: AsyncSession,
    org_id: uuid.UUID,
) -> Organisation:
    """Fetch an organisation by ID. Raises NotFoundError if missing."""
    result = await db.execute(
        select(Organisation).where(Organisation.id == org_id)
    )
    org = result.scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organisation not found.")
    return org


async def update_organisation(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
) -> Organisation:
    """
    Update organisation fields. Only non-None values are applied.
    The caller must already be verified as owner/admin.
    """
    org = await get_organisation(db, org_id)

    if name is not None:
        org.name = name
    if email is not None:
        org.email = email
    if phone is not None:
        org.phone = phone

    db.add(org)
    await db.flush()
    return org


async def list_members(
    db: AsyncSession,
    org_id: uuid.UUID,
) -> list[OrganisationMember]:
    """List all members of an organisation with user details loaded."""
    result = await db.execute(
        select(OrganisationMember)
        .where(OrganisationMember.organisation_id == org_id)
        .options(selectinload(OrganisationMember.user))
        .order_by(OrganisationMember.created_at)
    )
    return list(result.scalars().all())


async def add_member(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    email: str,
    role: OrgRole,
    full_name: str | None = None,
    password: str | None = None,
) -> OrganisationMember:
    """
    Add a user to the organisation.
    If the user does not yet exist and both full_name and password are supplied,
    create the user account first. Duplicate memberships are rejected.
    """
    # Prevent assigning owner role through add_member
    if role == OrgRole.OWNER:
        raise ForbiddenError("Cannot assign owner role through this endpoint.")

    # Find the user by email
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is None:
        if full_name and password:
            user = User(
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
            )
            db.add(user)
            await db.flush()
        else:
            raise NotFoundError(
                "No user found with this email. The user must register first."
            )

    # Check for duplicate membership
    result = await db.execute(
        select(OrganisationMember).where(
            OrganisationMember.organisation_id == org_id,
            OrganisationMember.user_id == user.id,
        )
    )
    if result.scalar_one_or_none() is not None:
        raise ConflictError("This user is already a member of the organisation.")

    membership = OrganisationMember(
        organisation_id=org_id,
        user_id=user.id,
        role=role,
    )
    db.add(membership)
    await db.flush()

    # Reload with user relationship
    await db.refresh(membership, attribute_names=["user"])
    return membership


async def get_user_membership(
    db: AsyncSession,
    user_id: uuid.UUID,
    org_id: uuid.UUID | None = None,
) -> OrganisationMember | None:
    """
    Get the user's organisation membership.
    When org_id is provided, verifies membership specifically in that organisation.
    Otherwise returns the user's primary (earliest) organisation membership.
    """
    stmt = (
        select(OrganisationMember)
        .where(OrganisationMember.user_id == user_id)
        .options(selectinload(OrganisationMember.organisation))
    )
    if org_id is not None:
        stmt = stmt.where(OrganisationMember.organisation_id == org_id)
    else:
        stmt = stmt.order_by(OrganisationMember.created_at).limit(1)

    result = await db.execute(stmt)
    return result.scalar_one_or_none()
