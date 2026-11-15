"""
Lead CRM API routes — leads, assignment, activity timeline, and notes.

POST   /leads                        — Create lead
GET    /leads                        — List/search/filter leads (role-scoped)
GET    /leads/assigned-to-me         — List leads assigned to current user
GET    /leads/{lead_id}              — Get lead details
PATCH  /leads/{lead_id}              — Update lead details/status
DELETE /leads/{lead_id}              — Soft-delete/archive lead (owner/admin)
POST   /leads/{lead_id}/assign       — Assign/reassign lead (owner/admin)
GET    /leads/{lead_id}/activities   — Get lead activity timeline
POST   /leads/{lead_id}/activities   — Record a lead activity
GET    /leads/{lead_id}/notes        — Get lead notes history
POST   /leads/{lead_id}/notes        — Add a note to a lead
"""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_org_membership, require_role
from app.core.database import get_db
from app.models.lead import LeadStatus
from app.models.organisation_member import OrganisationMember, OrgRole
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.lead import (
    LeadActivityCreate,
    LeadActivityResponse,
    LeadAssignRequest,
    LeadCreate,
    LeadNoteCreate,
    LeadNoteResponse,
    LeadResponse,
    LeadUpdate,
)
from app.services import lead_service

router = APIRouter(prefix="/leads", tags=["Leads"])


@router.post(
    "",
    response_model=LeadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_lead(
    body: LeadCreate,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> LeadResponse:
    """Create a lead manually with duplicate phone prevention."""
    lead = await lead_service.create_lead(
        db,
        membership=membership,
        data=body,
    )
    return LeadResponse.model_validate(lead)


@router.get("", response_model=PaginatedResponse[LeadResponse])
async def list_leads(
    search: str | None = Query(default=None, max_length=255),
    project_id: uuid.UUID | None = Query(default=None),
    lead_status: LeadStatus | None = Query(default=None, alias="status"),
    source: str | None = Query(default=None, max_length=100),
    assigned_user_id: uuid.UUID | None = Query(default=None),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[LeadResponse]:
    """
    List leads with search, filters, sorting, and pagination.
    Owners/Admins see all org leads; Salespeople see only leads assigned to them.
    """
    return await lead_service.list_leads(
        db,
        membership=membership,
        search=search,
        project_id=project_id,
        status=lead_status,
        source=source,
        assigned_user_id=assigned_user_id,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )


@router.get("/assigned-to-me", response_model=PaginatedResponse[LeadResponse])
async def list_assigned_to_me(
    search: str | None = Query(default=None, max_length=255),
    project_id: uuid.UUID | None = Query(default=None),
    lead_status: LeadStatus | None = Query(default=None, alias="status"),
    source: str | None = Query(default=None, max_length=100),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[LeadResponse]:
    """List leads assigned to the currently authenticated user."""
    return await lead_service.list_leads(
        db,
        membership=membership,
        search=search,
        project_id=project_id,
        status=lead_status,
        source=source,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
        assigned_to_me_only=True,
    )


@router.get("/{lead_id}", response_model=LeadResponse)
async def get_lead(
    lead_id: uuid.UUID,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> LeadResponse:
    """View individual lead details."""
    lead = await lead_service.get_lead(
        db,
        membership=membership,
        lead_id=lead_id,
    )
    return LeadResponse.model_validate(lead)


@router.patch("/{lead_id}", response_model=LeadResponse)
async def update_lead(
    lead_id: uuid.UUID,
    body: LeadUpdate,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> LeadResponse:
    """Update lead details or status within role permissions."""
    lead = await lead_service.update_lead(
        db,
        membership=membership,
        lead_id=lead_id,
        data=body,
    )
    return LeadResponse.model_validate(lead)


@router.delete("/{lead_id}", response_model=MessageResponse)
async def delete_lead(
    lead_id: uuid.UUID,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Soft-delete (archive) a lead. Requires owner or admin role."""
    await lead_service.delete_lead(
        db,
        membership=membership,
        lead_id=lead_id,
    )
    return MessageResponse(message="Lead archived successfully.")


@router.post("/{lead_id}/assign", response_model=LeadResponse)
async def assign_lead(
    lead_id: uuid.UUID,
    body: LeadAssignRequest,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> LeadResponse:
    """Assign or reassign a lead to a salesperson. Requires owner or admin role."""
    lead = await lead_service.assign_lead(
        db,
        membership=membership,
        lead_id=lead_id,
        assigned_user_id=body.assigned_user_id,
    )
    return LeadResponse.model_validate(lead)


@router.get("/{lead_id}/activities", response_model=list[LeadActivityResponse])
async def list_lead_activities(
    lead_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> list[LeadActivityResponse]:
    """Retrieve the activity timeline for a lead."""
    activities = await lead_service.list_activities(
        db,
        membership=membership,
        lead_id=lead_id,
        limit=limit,
        offset=offset,
    )
    return [LeadActivityResponse.model_validate(a) for a in activities]


@router.post(
    "/{lead_id}/activities",
    response_model=LeadActivityResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_lead_activity(
    lead_id: uuid.UUID,
    body: LeadActivityCreate,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> LeadActivityResponse:
    """Record a manual activity (e.g. call, site visit) on a lead."""
    activity = await lead_service.create_activity(
        db,
        membership=membership,
        lead_id=lead_id,
        data=body,
    )
    return LeadActivityResponse.model_validate(activity)


@router.get("/{lead_id}/notes", response_model=list[LeadNoteResponse])
async def list_lead_notes(
    lead_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> list[LeadNoteResponse]:
    """Retrieve the note history for a lead."""
    notes = await lead_service.list_notes(
        db,
        membership=membership,
        lead_id=lead_id,
        limit=limit,
        offset=offset,
    )
    return [LeadNoteResponse.model_validate(n) for n in notes]


@router.post(
    "/{lead_id}/notes",
    response_model=LeadNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_lead_note(
    lead_id: uuid.UUID,
    body: LeadNoteCreate,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> LeadNoteResponse:
    """Add a note to a lead and log it on the activity timeline."""
    note = await lead_service.create_note(
        db,
        membership=membership,
        lead_id=lead_id,
        data=body,
    )
    return LeadNoteResponse.model_validate(note)
