"""
Organisation management API routes.

GET   /organisations/current   — View current organisation
PATCH /organisations/current   — Update current organisation (owner/admin)
GET   /organisations/members   — List members
POST  /organisations/members   — Add a member (owner/admin)
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_org_membership, require_role
from app.core.database import get_db
from app.models.organisation_member import OrganisationMember, OrgRole
from app.schemas.organisation import (
    AddMemberRequest,
    MemberResponse,
    OrganisationResponse,
    OrganisationUpdate,
)
from app.services import organisation_service

router = APIRouter(prefix="/organisations", tags=["Organisations"])


@router.get("/current", response_model=OrganisationResponse)
async def get_current_organisation(
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> OrganisationResponse:
    """Get the current user's organisation."""
    org = await organisation_service.get_organisation(
        db, membership.organisation_id
    )
    return OrganisationResponse.model_validate(org)


@router.patch("/current", response_model=OrganisationResponse)
async def update_current_organisation(
    body: OrganisationUpdate,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> OrganisationResponse:
    """Update the current organisation. Requires owner or admin role."""
    org = await organisation_service.update_organisation(
        db,
        org_id=membership.organisation_id,
        name=body.name,
        email=body.email,
        phone=body.phone,
    )
    return OrganisationResponse.model_validate(org)


@router.get("/members", response_model=list[MemberResponse])
async def list_members(
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> list[MemberResponse]:
    """List all members of the current organisation."""
    members = await organisation_service.list_members(
        db, membership.organisation_id
    )
    return [MemberResponse.model_validate(m) for m in members]


@router.post("/members", response_model=MemberResponse, status_code=201)
async def add_member(
    body: AddMemberRequest,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> MemberResponse:
    """
    Add an existing user to the organisation. The user must have
    registered first. Requires owner or admin role.
    """
    new_member = await organisation_service.add_member(
        db,
        org_id=membership.organisation_id,
        email=body.email,
        role=body.role,
        full_name=body.full_name,
        password=body.password,
    )
    return MemberResponse.model_validate(new_member)
