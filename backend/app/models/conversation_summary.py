"""
ConversationSummary model — structured post-conversation summary saved to DB and linked to CRM lead.
"""

import uuid

from sqlalchemy import Boolean, ForeignKey, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class ConversationSummary(TimestampMixin, Base):
    __tablename__ = "conversation_summaries"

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
        unique=True,
        index=True,
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_requirements: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    budget: Mapped[str | None] = mapped_column(String(255), nullable=True)
    preferred_property: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    purchase_timeline: Mapped[str | None] = mapped_column(
        String(150), nullable=True
    )
    interest_level: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    questions_asked: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    objections_raised: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    information_provided: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    followup_requirements: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    recommended_next_action: Mapped[str] = mapped_column(Text, nullable=False)
    handoff_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    handoff_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    narrative_summary: Mapped[str] = mapped_column(Text, nullable=False)

    # Relationships
    conversation: Mapped["Conversation"] = relationship("Conversation")
    lead: Mapped["Lead"] = relationship("Lead")

    def __repr__(self) -> str:
        return f"<ConversationSummary conv={self.conversation_id} lead={self.lead_id}>"
