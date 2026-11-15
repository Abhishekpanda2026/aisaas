"""
ProjectKnowledge model — verified real estate knowledge scoped to organisation and project.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class KnowledgeCategory(str, enum.Enum):
    """Structured categories of real estate project knowledge."""

    OVERVIEW = "overview"
    LOCATION_LANDMARKS = "location_landmarks"
    CONFIGURATIONS_PRICING = "configurations_pricing"
    AMENITIES = "amenities"
    FLOOR_PLANS = "floor_plans"
    POSSESSION_RERA = "possession_rera"
    PAYMENT_PLANS = "payment_plans"
    FAQ = "faq"
    OTHER = "other"


class ProjectKnowledge(TimestampMixin, Base):
    __tablename__ = "project_knowledge"
    __table_args__ = (
        Index("ix_project_knowledge_org_project", "organisation_id", "project_id"),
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
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category: Mapped[KnowledgeCategory] = mapped_column(
        Enum(KnowledgeCategory, native_enum=False, length=40),
        nullable=False,
        default=KnowledgeCategory.OTHER,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    nearby_landmarks: Mapped[list[str] | None] = mapped_column(
        JSON, nullable=True
    )
    available_configurations: Mapped[list[str] | None] = mapped_column(
        JSON, nullable=True
    )
    price_range_info: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    amenities: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    floor_plan_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    possession_timeline: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    rera_registration_number: Mapped[str | None] = mapped_column(
        String(150), nullable=True
    )
    payment_plans: Mapped[str | None] = mapped_column(Text, nullable=True)
    faqs: Mapped[list[dict[str, str]] | None] = mapped_column(
        JSON, nullable=True
    )
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    effective_from: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    effective_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    source_reference: Mapped[str | None] = mapped_column(
        String(500), nullable=True
    )
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("project_knowledge.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, index=True
    )

    # Relationships
    organisation: Mapped["Organisation"] = relationship("Organisation")
    project: Mapped["Project"] = relationship("Project")

    def __repr__(self) -> str:
        return f"<ProjectKnowledge {self.title} project={self.project_id}>"
