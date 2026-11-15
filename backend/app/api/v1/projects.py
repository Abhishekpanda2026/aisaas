"""
Project management API routes.

POST   /projects               — Create project (owner/admin)
GET    /projects               — List/search/filter projects
GET    /projects/{project_id}  — Get project details
PATCH  /projects/{project_id}  — Update project (owner/admin)
DELETE /projects/{project_id}  — Archive/deactivate project (owner/admin)
"""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_org_membership, require_role
from app.core.database import get_db
from app.models.organisation_member import OrganisationMember, OrgRole
from app.models.project import ProjectStatus, PropertyType
from app.schemas.common import PaginatedResponse
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from app.services import project_service

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_project(
    body: ProjectCreate,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Create a real estate project in the current organisation."""
    project = await project_service.create_project(
        db,
        org_id=membership.organisation_id,
        data=body,
    )
    return ProjectResponse.model_validate(project)


@router.get("", response_model=PaginatedResponse[ProjectResponse])
async def list_projects(
    search: str | None = Query(default=None, max_length=255),
    project_status: ProjectStatus | None = Query(default=None, alias="status"),
    property_type: PropertyType | None = Query(default=None),
    location: str | None = Query(default=None, max_length=255),
    include_archived: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ProjectResponse]:
    """List, search, and filter projects in the current organisation."""
    return await project_service.list_projects(
        db,
        org_id=membership.organisation_id,
        search=search,
        status=project_status,
        property_type=property_type,
        location=location,
        include_archived=include_archived,
        page=page,
        page_size=page_size,
    )


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: uuid.UUID,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Get a single project by ID within the current organisation."""
    project = await project_service.get_project(
        db,
        org_id=membership.organisation_id,
        project_id=project_id,
    )
    return ProjectResponse.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: uuid.UUID,
    body: ProjectUpdate,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Update a project. Requires owner or admin role."""
    project = await project_service.update_project(
        db,
        org_id=membership.organisation_id,
        project_id=project_id,
        data=body,
    )
    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", response_model=ProjectResponse)
async def archive_project(
    project_id: uuid.UUID,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Archive and deactivate a project. Requires owner or admin role."""
    project = await project_service.archive_project(
        db,
        org_id=membership.organisation_id,
        project_id=project_id,
    )
    return ProjectResponse.model_validate(project)
