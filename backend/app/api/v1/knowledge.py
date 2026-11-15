"""
Real Estate Project Knowledge Base API routes.

POST   /projects/{project_id}/knowledge            — Add knowledge document (owner/admin)
GET    /projects/{project_id}/knowledge            — Retrieve verified project knowledge
GET    /projects/{project_id}/knowledge/integrity  — Audit KB conflicts, versions & gaps
PATCH  /knowledge/{knowledge_id}                   — Update knowledge document (owner/admin)
DELETE /knowledge/{knowledge_id}                   — Delete knowledge document (owner/admin)
"""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_org_membership, require_role
from app.core.database import get_db
from app.models.organisation_member import OrganisationMember, OrgRole
from app.models.project_knowledge import KnowledgeCategory
from app.schemas.common import MessageResponse
from app.schemas.knowledge import (
    KnowledgeConflictCandidate,
    ProjectKnowledgeCreate,
    ProjectKnowledgeIntegrityResponse,
    ProjectKnowledgeResponse,
    ProjectKnowledgeUpdate,
)
from app.services import knowledge_service

router = APIRouter(tags=["Project Knowledge"])


@router.post(
    "/projects/{project_id}/knowledge",
    response_model=ProjectKnowledgeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_project_knowledge(
    project_id: uuid.UUID,
    body: ProjectKnowledgeCreate,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> ProjectKnowledgeResponse:
    """Add verified knowledge details for a real estate project."""
    entry = await knowledge_service.create_project_knowledge(
        db,
        org_id=membership.organisation_id,
        project_id=project_id,
        data=body,
    )
    return ProjectKnowledgeResponse.model_validate(entry)


@router.get(
    "/projects/{project_id}/knowledge",
    response_model=list[ProjectKnowledgeResponse],
)
async def list_project_knowledge(
    project_id: uuid.UUID,
    category: KnowledgeCategory | None = Query(default=None),
    include_inactive: bool = Query(default=False),
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectKnowledgeResponse]:
    """List verified knowledge documents for a project in the current organisation."""
    entries = await knowledge_service.list_project_knowledge(
        db,
        org_id=membership.organisation_id,
        project_id=project_id,
        category=category,
        include_inactive=include_inactive,
    )
    return [ProjectKnowledgeResponse.model_validate(e) for e in entries]


@router.get(
    "/projects/{project_id}/knowledge/integrity",
    response_model=ProjectKnowledgeIntegrityResponse,
)
async def get_project_knowledge_integrity(
    project_id: uuid.UUID,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> ProjectKnowledgeIntegrityResponse:
    """Inspect active knowledge conflicts, effective entries, and unverified fields."""
    ctx = await knowledge_service.build_verified_project_context(
        db,
        org_id=membership.organisation_id,
        project_id=project_id,
    )
    return ProjectKnowledgeIntegrityResponse(
        project_id=project_id,
        active_entries_count=ctx.active_entries_count,
        conflicted_fields=ctx.conflicted_fields,
        missing_fields=ctx.missing_fields,
        conflicts={
            topic: [KnowledgeConflictCandidate(**cand) for cand in cands]
            for topic, cands in ctx.conflicts.items()
        },
        last_updated_at=ctx.last_updated_at,
    )


@router.patch(
    "/knowledge/{knowledge_id}",
    response_model=ProjectKnowledgeResponse,
)
async def update_project_knowledge(
    knowledge_id: uuid.UUID,
    body: ProjectKnowledgeUpdate,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> ProjectKnowledgeResponse:
    """Update a verified project knowledge entry."""
    entry = await knowledge_service.update_project_knowledge(
        db,
        org_id=membership.organisation_id,
        knowledge_id=knowledge_id,
        data=body,
    )
    return ProjectKnowledgeResponse.model_validate(entry)


@router.delete(
    "/knowledge/{knowledge_id}",
    response_model=MessageResponse,
)
async def delete_project_knowledge(
    knowledge_id: uuid.UUID,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Delete a project knowledge entry."""
    await knowledge_service.delete_project_knowledge(
        db,
        org_id=membership.organisation_id,
        knowledge_id=knowledge_id,
    )
    return MessageResponse(message="Project knowledge entry deleted successfully.")
