"""
AI Agent Configuration API routes.

POST   /agents                      — Create agent (owner/admin)
GET    /agents                      — List agents
GET    /agents/{agent_id}           — Get agent details
PATCH  /agents/{agent_id}           — Update agent (owner/admin)
POST   /agents/{agent_id}/activate    — Activate agent (owner/admin)
POST   /agents/{agent_id}/deactivate  — Deactivate agent (owner/admin)
"""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_org_membership, require_role
from app.core.database import get_db
from app.models.organisation_member import OrganisationMember, OrgRole
from app.schemas.agent import AgentCreate, AgentResponse, AgentUpdate
from app.schemas.common import PaginatedResponse
from app.services import agent_service

router = APIRouter(prefix="/agents", tags=["AI Agents"])


@router.post(
    "",
    response_model=AgentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_agent(
    body: AgentCreate,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    """Create a new AI voice agent configuration for the organisation."""
    agent = await agent_service.create_agent(
        db,
        org_id=membership.organisation_id,
        data=body,
    )
    return AgentResponse.model_validate(agent)


@router.get("", response_model=PaginatedResponse[AgentResponse])
async def list_agents(
    project_id: uuid.UUID | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AgentResponse]:
    """List AI agent configurations in the current organisation."""
    return await agent_service.list_agents(
        db,
        org_id=membership.organisation_id,
        project_id=project_id,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(
    agent_id: uuid.UUID,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    """Retrieve a specific AI agent configuration."""
    agent = await agent_service.get_agent(
        db,
        org_id=membership.organisation_id,
        agent_id=agent_id,
    )
    return AgentResponse.model_validate(agent)


@router.patch("/{agent_id}", response_model=AgentResponse)
async def update_agent(
    agent_id: uuid.UUID,
    body: AgentUpdate,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    """Update an AI agent configuration. Requires owner or admin role."""
    agent = await agent_service.update_agent(
        db,
        org_id=membership.organisation_id,
        agent_id=agent_id,
        data=body,
    )
    return AgentResponse.model_validate(agent)


@router.post("/{agent_id}/activate", response_model=AgentResponse)
async def activate_agent(
    agent_id: uuid.UUID,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    """Activate an AI agent configuration."""
    agent = await agent_service.set_agent_active_status(
        db,
        org_id=membership.organisation_id,
        agent_id=agent_id,
        is_active=True,
    )
    return AgentResponse.model_validate(agent)


@router.post("/{agent_id}/deactivate", response_model=AgentResponse)
async def deactivate_agent(
    agent_id: uuid.UUID,
    membership: OrganisationMember = Depends(
        require_role(OrgRole.OWNER, OrgRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    """Deactivate an AI agent configuration."""
    agent = await agent_service.set_agent_active_status(
        db,
        org_id=membership.organisation_id,
        agent_id=agent_id,
        is_active=False,
    )
    return AgentResponse.model_validate(agent)
