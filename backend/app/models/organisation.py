"""
Organisation model — the tenant root entity.
Every business record will reference an organisation.
"""

import uuid

from sqlalchemy import String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Organisation(TimestampMixin, Base):
    __tablename__ = "organisations"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Relationships
    members: Mapped[list["OrganisationMember"]] = relationship(
        "OrganisationMember",
        back_populates="organisation",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<Organisation {self.name}>"
