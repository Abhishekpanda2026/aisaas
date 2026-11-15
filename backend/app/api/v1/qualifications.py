"""
Lead Qualification API routes.

GET   /leads/{lead_id}/qualification  — View structured lead qualification & scoring
PATCH /leads/{lead_id}/qualification  — Update qualification fields & recompute score
"""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_org_membership
from app.core.database import get_db
from app.models.organisation_member import OrganisationMember
from app.schemas.qualification import (
    LeadQualificationResponse,
    LeadQualificationUpdate,
)
from app.services import qualification_service

router = APIRouter(prefix="/leads", tags=["Lead Qualification"])


@router.get("/{lead_id}/qualification", response_model=LeadQualificationResponse)
async def get_lead_qualification(
    lead_id: uuid.UUID,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> LeadQualificationResponse:
    """Retrieve structured lead qualification intelligence with score breakdown."""
    qual = await qualification_service.get_lead_qualification(
        db,
        membership=membership,
        lead_id=lead_id,
    )
    return LeadQualificationResponse.model_validate(qual)


@router.patch(
    "/{lead_id}/qualification", response_model=LeadQualificationResponse
)
async def update_lead_qualification(
    lead_id: uuid.UUID,
    body: LeadQualificationUpdate,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> LeadQualificationResponse:
    """Manually update qualification fields and safely sync changes back to CRM."""
    qual = await qualification_service.update_lead_qualification_manual(
        db,
        membership=membership,
        lead_id=lead_id,
        data=body,
    )
    return LeadQualificationResponse.model_validate(qual)
