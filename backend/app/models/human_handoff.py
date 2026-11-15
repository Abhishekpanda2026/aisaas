"""
HumanHandoff model — structured escalation records transferring AI conversations to human salespeople.
"""

import enum
import uuid

from sqlalchemy import Enum, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class HandoffTriggerReason(str, enum.Enum):
    """Reasons for transferring a conversation to a human salesperson."""

    CUSTOMER_REQUESTED_HUMAN = "customer_requested_human"
    OUTSIDE_KNOWLEDGE_BASE = "outside_knowledge_base"
    PRICE_NEGOTIATION = "price_negotiation"
    SITE_VISIT_REQUESTED = "site_visit_requested"
    LOW_AI_CONFIDENCE = "low_ai_confidence"
    COMPLEX_CONCERN = "complex_concern"
    MANUAL = "manual"


class HandoffStatus(str, enum.Enum):
    """Status of a human handoff task."""

    PENDING = "pending"
    ACKNOWLEDGED = "acknowledged"
    COMPLETED = "completed"


class HumanHandoff(TimestampMixin, Base):
    __tablename__ = "human_handoffs"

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
    lead_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    triggered_by: Mapped[str] = mapped_column(
        String(30), nullable=False, default="ai"
    )
    trigger_reason: Mapped[HandoffTriggerReason] = mapped_column(
        Enum(HandoffTriggerReason, native_enum=False, length=40),
        nullable=False,
        index=True,
    )
    reason_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[HandoffStatus] = mapped_column(
        Enum(HandoffStatus, native_enum=False, length=30),
        nullable=False,
        default=HandoffStatus.PENDING,
        index=True,
    )

    # Relationships
    conversation: Mapped["Conversation"] = relationship("Conversation")
    lead: Mapped["Lead"] = relationship("Lead")
    assigned_user: Mapped["User | None"] = relationship("User")

    def __repr__(self) -> str:
        return f"<HumanHandoff {self.trigger_reason} conv={self.conversation_id}>"
