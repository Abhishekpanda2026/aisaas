"""
Project model — real estate projects belonging to an organisation.
"""

import enum
import uuid
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class PropertyType(str, enum.Enum):
    """Supported real estate property types."""

    APARTMENT = "apartment"
    VILLA = "villa"
    PLOT = "plot"
    COMMERCIAL = "commercial"
    OTHER = "other"


class ProjectStatus(str, enum.Enum):
    """Lifecycle status of a real estate project."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    COMPLETED = "completed"


class Project(TimestampMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (
        Index("ix_projects_org_created_at", "organisation_id", "created_at"),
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
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    property_type: Mapped[PropertyType] = mapped_column(
        Enum(PropertyType, native_enum=False, length=30),
        nullable=False,
        default=PropertyType.APARTMENT,
    )
    location: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )
    starting_price: Mapped[Decimal | None] = mapped_column(
        Numeric(15, 2), nullable=True
    )
    maximum_price: Mapped[Decimal | None] = mapped_column(
        Numeric(15, 2), nullable=True
    )
    status: Mapped[ProjectStatus] = mapped_column(
        Enum(ProjectStatus, native_enum=False, length=30),
        nullable=False,
        default=ProjectStatus.ACTIVE,
        index=True,
    )
    is_archived: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )

    # Relationships
    organisation: Mapped["Organisation"] = relationship("Organisation")
    leads: Mapped[list["Lead"]] = relationship(
        "Lead",
        back_populates="project",
    )

    def __repr__(self) -> str:
        return f"<Project {self.name} org={self.organisation_id}>"
