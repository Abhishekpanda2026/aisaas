"""
Conversation & ConversationMessage models — stateful multi-turn AI interaction sessions
designed to decouple conversation intelligence from future telephony/STT/TTS channels.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, _utc_now


class ConversationStatus(str, enum.Enum):
    """Lifecycle states of an AI conversation session."""

    CREATED = "created"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    TRANSFERRED_TO_HUMAN = "transferred_to_human"


class MessageRole(str, enum.Enum):
    """Speaker role in a conversation turn."""

    ASSISTANT = "assistant"
    CUSTOMER = "customer"
    SYSTEM = "system"


class Conversation(TimestampMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversations_org_created", "organisation_id", "created_at"),
        Index("ix_conversations_org_lead", "organisation_id", "lead_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    organisation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    agent_config_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("agent_configs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    channel: Mapped[str] = mapped_column(
        String(30), nullable=False, default="simulated_voice"
    )
    status: Mapped[ConversationStatus] = mapped_column(
        Enum(ConversationStatus, native_enum=False, length=35),
        nullable=False,
        default=ConversationStatus.CREATED,
        index=True,
    )
    preferred_language: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    identity_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    convenient_time_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    turn_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    unanswered_questions_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    extracted_requirements: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=dict
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    organisation: Mapped["Organisation"] = relationship("Organisation")
    project: Mapped["Project | None"] = relationship("Project")
    lead: Mapped["Lead"] = relationship("Lead")
    agent_config: Mapped["AgentConfig"] = relationship("AgentConfig")
    messages: Mapped[list["ConversationMessage"]] = relationship(
        "ConversationMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Conversation {self.id} status={self.status}>"


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"
    __table_args__ = (
        Index("ix_conv_messages_conv_created", "conversation_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    organisation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[MessageRole] = mapped_column(
        Enum(MessageRole, native_enum=False, length=20),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    detected_language: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    confidence_score: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )
    low_confidence: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        nullable=False,
        index=True,
    )

    # Relationships
    conversation: Mapped["Conversation"] = relationship(
        "Conversation", back_populates="messages"
    )

    def __repr__(self) -> str:
        return f"<ConversationMessage {self.role} conv={self.conversation_id}>"
