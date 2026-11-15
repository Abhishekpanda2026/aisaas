"""
Role-based permission checkers for use as FastAPI dependencies.
"""

from fastapi import HTTPException, status

from app.models.organisation_member import OrganisationMember, OrgRole


class RoleChecker:
    """
    Callable dependency that verifies the current user's organisation role.

    Usage in a route::

        @router.patch("/current")
        async def update_org(
            membership: OrganisationMember = Depends(require_admin_or_owner),
        ):
            ...
    """

    def __init__(self, allowed_roles: list[OrgRole]) -> None:
        self.allowed_roles = allowed_roles

    def __call__(self, membership: OrganisationMember) -> OrganisationMember:
        if membership.role not in self.allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return membership


# Pre-built checkers for common role requirements
require_owner = RoleChecker([OrgRole.OWNER])
require_admin_or_owner = RoleChecker([OrgRole.OWNER, OrgRole.ADMIN])
require_any_member = RoleChecker([OrgRole.OWNER, OrgRole.ADMIN, OrgRole.SALESPERSON])
