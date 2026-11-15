"""
AgentConfig model — per-organisation (and optionally per-project) AI voice agent settings.
"""

import uuid

from sqlalchemy import Boolean, ForeignKey, Index, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

DEFAULT_FALLBACK_RESPONSE = (
    "I do not have that exact detail verified right now. "
    "Our sales team will confirm this for you directly."
)

DEFAULT_QUALIFICATION_WEIGHTS = {
    "budget": 25,
    "timeline": 25,
    "interest_or_visit": 25,
    "configuration_and_location": 15,
    "contact_and_purpose": 10,
}


def _default_supported_languages() -> list[str]:
    return ["english", "hindi", "hinglish"]


def _default_qualification_weights() -> dict[str, int]:
    return dict(DEFAULT_QUALIFICATION_WEIGHTS)


class AgentConfig(TimestampMixin, Base):
    __tablename__ = "agent_configs"
    __table_args__ = (
        Index("ix_agent_configs_org_project", "organisation_id", "project_id"),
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
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    supported_languages: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=_default_supported_languages
    )
    default_language: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    personality_tone: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="polite, warm, consultative, respectful Indian real estate advisor",
    )
    welcome_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    business_introduction: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    qualification_questions: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    call_objectives: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    faqs: Mapped[list[dict[str, str]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    fallback_response: Mapped[str] = mapped_column(
        Text, nullable=False, default=DEFAULT_FALLBACK_RESPONSE
    )
    human_handoff_instructions: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    qualification_weights: Mapped[dict[str, int]] = mapped_column(
        JSON, nullable=False, default=_default_qualification_weights
    )
    max_duration_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, default=600
    )
    max_turns: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, index=True
    )

    # Relationships
    organisation: Mapped["Organisation"] = relationship("Organisation")
    project: Mapped["Project | None"] = relationship("Project")

    def __repr__(self) -> str:
        return f"<AgentConfig {self.name} org={self.organisation_id}>"
