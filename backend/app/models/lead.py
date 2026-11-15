"""
Lead model — prospective buyers managed within an organisation's CRM.
"""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.project import PropertyType


class LeadStatus(str, enum.Enum):
    """Lead pipeline statuses for Milestone 2 CRM."""

    NEW = "new"
    CONTACTED = "contacted"
    INTERESTED = "interested"
    QUALIFIED = "qualified"
    SITE_VISIT_SCHEDULED = "site_visit_scheduled"
    SITE_VISIT_COMPLETED = "site_visit_completed"
    NEGOTIATION = "negotiation"
    CONVERTED = "converted"
    LOST = "lost"


class Lead(TimestampMixin, Base):
    __tablename__ = "leads"
    __table_args__ = (
        Index("ix_leads_created_at", "created_at"),
        Index("ix_leads_org_created_at", "organisation_id", "created_at"),
        Index(
            "uq_leads_org_phone_active",
            "organisation_id",
            "phone",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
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
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source: Mapped[str | None] = mapped_column(
        String(100), nullable=True, index=True
    )
    budget_min: Mapped[Decimal | None] = mapped_column(
        Numeric(15, 2), nullable=True
    )
    budget_max: Mapped[Decimal | None] = mapped_column(
        Numeric(15, 2), nullable=True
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
    purchase_timeline: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    status: Mapped[LeadStatus] = mapped_column(
        Enum(LeadStatus, native_enum=False, length=30),
        nullable=False,
        default=LeadStatus.NEW,
        index=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    organisation: Mapped["Organisation"] = relationship("Organisation")
    project: Mapped["Project | None"] = relationship(
        "Project",
        back_populates="leads",
    )
    assigned_user: Mapped["User | None"] = relationship("User")
    activities: Mapped[list["LeadActivity"]] = relationship(
        "LeadActivity",
        back_populates="lead",
        cascade="all, delete-orphan",
    )
    lead_notes: Mapped[list["LeadNote"]] = relationship(
        "LeadNote",
        back_populates="lead",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Lead {self.full_name} phone={self.phone} org={self.organisation_id}>"
