"""
Pydantic schemas for AI Conversations, Message Turns, Summaries, and Human Handoffs.
"""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.conversation import ConversationStatus, MessageRole
from app.models.human_handoff import HandoffStatus, HandoffTriggerReason
from app.schemas.project import _normalize_enum_str
from app.schemas.qualification import LeadQualificationResponse


class ConversationCreate(BaseModel):
    """Request to start an AI conversation session for a CRM lead."""

    lead_id: uuid.UUID
    agent_config_id: uuid.UUID
    project_id: uuid.UUID | None = None
    channel: str = Field(default="simulated_voice", min_length=1, max_length=30)
    start_immediately: bool = True


class CustomerMessageCreate(BaseModel):
    """Incoming buyer message turn in a conversation session."""

    content: str = Field(min_length=1, max_length=4000)
    detected_language: str | None = Field(default=None, max_length=50)

    @field_validator("detected_language")
    @classmethod
    def _normalize_language(cls, value: str | None) -> str | None:
        if value is None:
            return None
        norm = value.strip().lower()
        return norm or None


class ConversationHandoffRequest(BaseModel):
    """Manual escalation request to hand off a conversation to a human salesperson."""

    trigger_reason: HandoffTriggerReason = HandoffTriggerReason.MANUAL
    reason_details: str | None = Field(default=None, max_length=2000)
    assigned_user_id: uuid.UUID | None = None

    @field_validator("trigger_reason", mode="before")
    @classmethod
    def _normalize_reason(cls, value: Any) -> Any:
        return _normalize_enum_str(value)


class ConversationMessageResponse(BaseModel):
    """Single message turn stored in conversation history."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    conversation_id: uuid.UUID
    role: MessageRole
    content: str
    detected_language: str | None
    confidence_score: float | None
    low_confidence: bool
    metadata_json: dict[str, Any] | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationSummaryResponse(BaseModel):
    """Structured post-conversation summary."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    conversation_id: uuid.UUID
    lead_id: uuid.UUID
    customer_requirements: str | None
    budget: str | None
    preferred_property: str | None
    purchase_timeline: str | None
    interest_level: str | None
    questions_asked: list[str]
    objections_raised: list[str]
    information_provided: list[str]
    followup_requirements: str | None
    recommended_next_action: str
    handoff_required: bool
    handoff_reason: str | None
    narrative_summary: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class HumanHandoffResponse(BaseModel):
    """Human salesperson escalation record."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    conversation_id: uuid.UUID
    lead_id: uuid.UUID
    assigned_user_id: uuid.UUID | None
    triggered_by: str
    trigger_reason: HandoffTriggerReason
    reason_details: str | None
    summary_text: str
    status: HandoffStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationListItemResponse(BaseModel):
    """Conversation session overview."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    project_id: uuid.UUID | None
    lead_id: uuid.UUID
    agent_config_id: uuid.UUID
    channel: str
    status: ConversationStatus
    preferred_language: str | None
    identity_confirmed: bool
    convenient_time_confirmed: bool
    turn_count: int
    unanswered_questions_count: int
    extracted_requirements: dict[str, Any]
    last_error: str | None
    started_at: datetime | None
    ended_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationDetailResponse(ConversationListItemResponse):
    """Full conversation details with message transcript, summary, and handoffs."""

    messages: list[ConversationMessageResponse] = Field(default_factory=list)
    qualification: LeadQualificationResponse | None = None
    summary: ConversationSummaryResponse | None = None
    handoffs: list[HumanHandoffResponse] = Field(default_factory=list)


class ConversationTurnResponse(BaseModel):
    """Result of sending a customer message turn."""

    conversation: ConversationListItemResponse
    customer_message: ConversationMessageResponse
    assistant_message: ConversationMessageResponse
    qualification: LeadQualificationResponse | None = None
    summary: ConversationSummaryResponse | None = None
    handoff: HumanHandoffResponse | None = None
    fallback_used: bool = False


class ConversationCompleteResponse(BaseModel):
    """Result of completing a conversation and generating its summary."""

    conversation: ConversationListItemResponse
    summary: ConversationSummaryResponse
    qualification: LeadQualificationResponse | None = None


class ConversationHandoffResponse(BaseModel):
    """Result of handing off a conversation to a human salesperson."""

    conversation: ConversationListItemResponse
    handoff: HumanHandoffResponse
    summary: ConversationSummaryResponse
    qualification: LeadQualificationResponse | None = None
