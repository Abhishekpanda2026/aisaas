"""
AI Agent Configuration service — CRUD, project verification, and activation lifecycle.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_config import AgentConfig
from app.models.project import Project
from app.schemas.agent import AgentCreate, AgentResponse, AgentUpdate
from app.schemas.common import PaginatedResponse
from app.utils.exceptions import NotFoundError


async def _verify_active_project_in_org(
    db: AsyncSession,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
) -> Project:
    """Verify a project belongs to the caller's organisation and is not archived."""
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.organisation_id == org_id,
            Project.is_archived.is_(False),
        )
    )
    project = result.scalar_one_or_none()
    if project is None:
        raise NotFoundError("Project not found in your organisation.")
    return project


async def create_agent(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    data: AgentCreate,
) -> AgentConfig:
    """Create a new AI agent configuration scoped to the verified organisation."""
    if data.project_id is not None:
        await _verify_active_project_in_org(db, org_id, data.project_id)

    agent = AgentConfig(
        organisation_id=org_id,
        project_id=data.project_id,
        name=data.name.strip(),
        supported_languages=list(data.supported_languages),
        default_language=data.default_language,
        personality_tone=data.personality_tone.strip(),
        welcome_message=data.welcome_message,
        business_introduction=data.business_introduction,
        qualification_questions=list(data.qualification_questions),
        call_objectives=list(data.call_objectives),
        faqs=[item.model_dump() for item in data.faqs],
        fallback_response=data.fallback_response.strip(),
        human_handoff_instructions=data.human_handoff_instructions,
        qualification_weights=dict(data.qualification_weights),
        max_duration_seconds=data.max_duration_seconds,
        max_turns=data.max_turns,
        is_active=data.is_active,
    )
    db.add(agent)
    await db.flush()
    await db.refresh(agent)
    return agent


async def get_agent(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    agent_id: uuid.UUID,
) -> AgentConfig:
    """Fetch an AI agent configuration strictly within the caller's organisation."""
    result = await db.execute(
        select(AgentConfig).where(
            AgentConfig.id == agent_id,
            AgentConfig.organisation_id == org_id,
        )
    )
    agent = result.scalar_one_or_none()
    if agent is None:
        raise NotFoundError("AI agent not found.")
    return agent


async def list_agents(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID | None = None,
    is_active: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[AgentResponse]:
    """List AI agent configurations belonging to the caller's organisation."""
    filters = [AgentConfig.organisation_id == org_id]
    if project_id is not None:
        filters.append(AgentConfig.project_id == project_id)
    if is_active is not None:
        filters.append(AgentConfig.is_active.is_(is_active))

    total = (
        await db.execute(select(func.count(AgentConfig.id)).where(*filters))
    ).scalar_one()

    offset = (page - 1) * page_size
    agents = list(
        (
            await db.execute(
                select(AgentConfig)
                .where(*filters)
                .order_by(AgentConfig.created_at.desc())
                .offset(offset)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )

    total_pages = (total + page_size - 1) // page_size if total > 0 else 0
    return PaginatedResponse[AgentResponse](
        items=[AgentResponse.model_validate(a) for a in agents],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


async def update_agent(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    agent_id: uuid.UUID,
    data: AgentUpdate,
) -> AgentConfig:
    """Update an AI agent configuration within the caller's organisation."""
    agent = await get_agent(db, org_id=org_id, agent_id=agent_id)
    updates = data.model_dump(exclude_unset=True)

    if "project_id" in updates and updates["project_id"] is not None:
        await _verify_active_project_in_org(db, org_id, updates["project_id"])

    for field, value in updates.items():
        if field == "supported_languages" and value is not None:
            setattr(agent, field, list(value))
        elif field == "qualification_questions" and value is not None:
            setattr(agent, field, list(value))
        elif field == "call_objectives" and value is not None:
            setattr(agent, field, list(value))
        elif field == "qualification_weights" and value is not None:
            setattr(agent, field, dict(value))
        elif field == "faqs" and value is not None:
            setattr(
                agent,
                field,
                [
                    item.model_dump() if hasattr(item, "model_dump") else dict(item)
                    for item in value
                ],
            )
        else:
            setattr(agent, field, value)

    db.add(agent)
    await db.flush()
    await db.refresh(agent)
    return agent


async def set_agent_active_status(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    agent_id: uuid.UUID,
    is_active: bool,
) -> AgentConfig:
    """Activate or deactivate an AI agent configuration."""
    agent = await get_agent(db, org_id=org_id, agent_id=agent_id)
    agent.is_active = is_active
    db.add(agent)
    await db.flush()
    await db.refresh(agent)
    return agent
