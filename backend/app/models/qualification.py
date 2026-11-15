"""
LeadQualification model — structured qualification intelligence, transparent scoring breakdown,
and audit history linked 1-to-1 with an existing CRM lead.
"""

import enum
import uuid
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Enum,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.project import PropertyType


class QualificationCategory(str, enum.Enum):
    """Lead qualification tier / classification."""

    HOT_LEAD = "hot_lead"
    WARM_LEAD = "warm_lead"
    COLD_LEAD = "cold_lead"
    NOT_INTERESTED = "not_interested"
    FOLLOWUP_REQUIRED = "followup_required"


class PurchasePurpose(str, enum.Enum):
    """Buyer's intended property usage."""

    SELF_USE = "self_use"
    INVESTMENT = "investment"
    BOTH = "both"


class InterestLevel(str, enum.Enum):
    """Observed level of buyer interest."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


class LeadQualification(TimestampMixin, Base):
    __tablename__ = "lead_qualifications"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    organisation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("leads.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    latest_conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    preferred_project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    customer_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    preferred_language: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    budget_min: Mapped[Decimal | None] = mapped_column(
        Numeric(15, 2), nullable=True
    )
    budget_max: Mapped[Decimal | None] = mapped_column(
        Numeric(15, 2), nullable=True
    )
    budget_range_text: Mapped[str | None] = mapped_column(
        String(150), nullable=True
    )
    preferred_location: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    property_type: Mapped[PropertyType | None] = mapped_column(
        Enum(PropertyType, native_enum=False, length=30),
        nullable=True,
    )
    preferred_configuration: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    purpose: Mapped[PurchasePurpose | None] = mapped_column(
        Enum(PurchasePurpose, native_enum=False, length=30),
        nullable=True,
    )
    purchase_timeline: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    preferred_project_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    financing_requirements: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    important_preferences: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    questions_or_concerns: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    objections_raised: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    interest_level: Mapped[InterestLevel | None] = mapped_column(
        Enum(InterestLevel, native_enum=False, length=20),
        nullable=True,
    )
    site_visit_interested: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    do_not_contact: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    callback_requested: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    qualification_score: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    score_breakdown: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=dict
    )
    category: Mapped[QualificationCategory] = mapped_column(
        Enum(QualificationCategory, native_enum=False, length=30),
        nullable=False,
        default=QualificationCategory.COLD_LEAD,
        index=True,
    )
    category_reasoning: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="Initial qualification record created; awaiting buyer inputs.",
    )
    original_lead_snapshot: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=dict
    )
    change_history: Mapped[list[dict]] = mapped_column(
        JSON, nullable=False, default=list
    )

    # Relationships
    organisation: Mapped["Organisation"] = relationship("Organisation")
    lead: Mapped["Lead"] = relationship("Lead")
    preferred_project: Mapped["Project | None"] = relationship("Project")

    def __repr__(self) -> str:
        return (
            f"<LeadQualification lead={self.lead_id} "
            f"category={self.category} score={self.qualification_score}>"
        )
