"""
AI Conversations, Message Turns, Completion, Handoff, and Summaries API routes.

POST /conversations                        — Start AI conversation session
GET  /conversations                        — List conversations (role-scoped)
GET  /conversations/{conversation_id}      — Get conversation details & transcript
POST /conversations/{conversation_id}/messages  — Send buyer message turn
POST /conversations/{conversation_id}/complete  — Complete session & generate summary
POST /conversations/{conversation_id}/handoff   — Transfer to human salesperson
GET  /conversations/{conversation_id}/summary   — Retrieve structured summary
"""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_org_membership
from app.core.database import get_db
from app.integrations.llm.base import BaseLLMProvider
from app.integrations.llm.factory import get_llm_provider
from app.models.conversation import ConversationStatus
from app.models.organisation_member import OrganisationMember
from app.schemas.common import PaginatedResponse
from app.schemas.conversation import (
    ConversationCompleteResponse,
    ConversationCreate,
    ConversationDetailResponse,
    ConversationHandoffRequest,
    ConversationHandoffResponse,
    ConversationListItemResponse,
    ConversationSummaryResponse,
    ConversationTurnResponse,
    CustomerMessageCreate,
)
from app.services import conversation_service

router = APIRouter(prefix="/conversations", tags=["AI Conversations"])


@router.post(
    "",
    response_model=ConversationDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    body: ConversationCreate,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    """Start a new AI conversation session for an authorised lead."""
    return await conversation_service.create_conversation(
        db,
        membership=membership,
        data=body,
    )


@router.get("", response_model=PaginatedResponse[ConversationListItemResponse])
async def list_conversations(
    lead_id: uuid.UUID | None = Query(default=None),
    conv_status: ConversationStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ConversationListItemResponse]:
    """List conversations scoped to the caller's organisation and RBAC."""
    return await conversation_service.list_conversations(
        db,
        membership=membership,
        lead_id=lead_id,
        status=conv_status,
        page=page,
        page_size=page_size,
    )


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: uuid.UUID,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    """Get conversation state, message history, qualification, summary, and handoffs."""
    return await conversation_service.get_conversation(
        db,
        membership=membership,
        conversation_id=conversation_id,
    )


@router.post(
    "/{conversation_id}/messages",
    response_model=ConversationTurnResponse,
)
async def send_customer_message(
    conversation_id: uuid.UUID,
    body: CustomerMessageCreate,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
    llm_provider: BaseLLMProvider = Depends(get_llm_provider),
) -> ConversationTurnResponse:
    """Submit a buyer message turn and receive the grounded AI agent response."""
    return await conversation_service.process_customer_message(
        db,
        membership=membership,
        conversation_id=conversation_id,
        data=body,
        llm_provider=llm_provider,
    )


@router.post(
    "/{conversation_id}/complete",
    response_model=ConversationCompleteResponse,
)
async def complete_conversation(
    conversation_id: uuid.UUID,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> ConversationCompleteResponse:
    """Complete a conversation session and save its structured CRM summary."""
    return await conversation_service.complete_conversation(
        db,
        membership=membership,
        conversation_id=conversation_id,
    )


@router.post(
    "/{conversation_id}/handoff",
    response_model=ConversationHandoffResponse,
)
async def handoff_conversation(
    conversation_id: uuid.UUID,
    body: ConversationHandoffRequest,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> ConversationHandoffResponse:
    """Escalate and transfer a conversation to a human salesperson."""
    return await conversation_service.handoff_conversation(
        db,
        membership=membership,
        conversation_id=conversation_id,
        data=body,
    )


@router.get(
    "/{conversation_id}/summary",
    response_model=ConversationSummaryResponse,
)
async def get_conversation_summary(
    conversation_id: uuid.UUID,
    membership: OrganisationMember = Depends(get_current_org_membership),
    db: AsyncSession = Depends(get_db),
) -> ConversationSummaryResponse:
    """Retrieve the structured post-conversation summary."""
    return await conversation_service.get_conversation_summary(
        db,
        membership=membership,
        conversation_id=conversation_id,
    )
