"""
Project service — CRUD, search/filtering, archiving, and strict tenant isolation.
"""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project, ProjectStatus, PropertyType
from app.schemas.common import PaginatedResponse
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from app.utils.exceptions import NotFoundError, ValidationError


async def create_project(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    data: ProjectCreate,
) -> Project:
    """Create a new real estate project scoped to the verified organisation."""
    project = Project(
        organisation_id=org_id,
        name=data.name,
        description=data.description,
        property_type=data.property_type,
        location=data.location,
        starting_price=data.starting_price,
        maximum_price=data.maximum_price,
        status=data.status,
    )
    db.add(project)
    await db.flush()
    await db.refresh(project)
    return project


async def get_project(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
) -> Project:
    """
    Fetch a project by ID strictly within the caller's organisation.
    Raises NotFoundError if the project does not exist or belongs to another org.
    """
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.organisation_id == org_id,
        )
    )
    project = result.scalar_one_or_none()
    if project is None:
        raise NotFoundError("Project not found.")
    return project


async def list_projects(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    search: str | None = None,
    status: ProjectStatus | None = None,
    property_type: PropertyType | None = None,
    location: str | None = None,
    include_archived: bool = False,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[ProjectResponse]:
    """List projects belonging to the caller's organisation with filters and pagination."""
    filters = [Project.organisation_id == org_id]

    if not include_archived:
        filters.append(Project.is_archived.is_(False))
    if status is not None:
        filters.append(Project.status == status)
    if property_type is not None:
        filters.append(Project.property_type == property_type)
    if location:
        filters.append(Project.location.ilike(f"%{location.strip()}%"))
    if search:
        q = f"%{search.strip()}%"
        filters.append(
            or_(
                Project.name.ilike(q),
                Project.location.ilike(q),
                Project.description.ilike(q),
            )
        )

    count_stmt = select(func.count(Project.id)).where(*filters)
    total = (await db.execute(count_stmt)).scalar_one()

    offset = (page - 1) * page_size
    items_stmt = (
        select(Project)
        .where(*filters)
        .order_by(Project.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    projects = list((await db.execute(items_stmt)).scalars().all())

    total_pages = (total + page_size - 1) // page_size if total > 0 else 0
    return PaginatedResponse[ProjectResponse](
        items=[ProjectResponse.model_validate(p) for p in projects],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


async def update_project(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    data: ProjectUpdate,
) -> Project:
    """Update a project within the caller's organisation."""
    project = await get_project(db, org_id=org_id, project_id=project_id)

    updates = data.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(project, field, value)

    if (
        project.starting_price is not None
        and project.maximum_price is not None
        and project.maximum_price < project.starting_price
    ):
        raise ValidationError(
            "maximum_price must be greater than or equal to starting_price."
        )

    db.add(project)
    await db.flush()
    await db.refresh(project)
    return project


async def archive_project(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
) -> Project:
    """Safely archive and deactivate a project instead of hard deleting."""
    project = await get_project(db, org_id=org_id, project_id=project_id)
    project.is_archived = True
    project.status = ProjectStatus.INACTIVE

    db.add(project)
    await db.flush()
    await db.refresh(project)
    return project
