"""
Pydantic schemas for Real Estate Project Knowledge Base entries,
versioning, effective dates, superseding, and conflict auditing.
"""

import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.models.project_knowledge import KnowledgeCategory
from app.schemas.agent import FAQItem
from app.schemas.project import _normalize_enum_str


def _normalize_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class ProjectKnowledgeCreate(BaseModel):
    """Payload to create a project knowledge document."""

    category: KnowledgeCategory = KnowledgeCategory.OTHER
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=10000)
    nearby_landmarks: list[str] | None = None
    available_configurations: list[str] | None = None
    price_range_info: str | None = Field(default=None, max_length=255)
    amenities: list[str] | None = None
    floor_plan_details: str | None = Field(default=None, max_length=5000)
    possession_timeline: str | None = Field(default=None, max_length=255)
    rera_registration_number: str | None = Field(default=None, max_length=150)
    payment_plans: str | None = Field(default=None, max_length=5000)
    faqs: list[FAQItem] | None = None
    metadata_json: dict[str, Any] | None = None
    version: int | None = Field(default=None, ge=1)
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    source_reference: str | None = Field(default=None, max_length=500)
    supersedes_id: uuid.UUID | None = None
    is_active: bool = True

    @field_validator("category", mode="before")
    @classmethod
    def _normalize_category(cls, value: Any) -> Any:
        return _normalize_enum_str(value)

    @model_validator(mode="after")
    def _validate_effective_window(self) -> "ProjectKnowledgeCreate":
        self.effective_from = _normalize_utc(self.effective_from)
        self.effective_until = _normalize_utc(self.effective_until)
        if (
            self.effective_from is not None
            and self.effective_until is not None
            and self.effective_until <= self.effective_from
        ):
            raise ValueError("effective_until must be later than effective_from.")
        return self


class ProjectKnowledgeUpdate(BaseModel):
    """Partial update payload for a project knowledge document."""

    category: KnowledgeCategory | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    content: str | None = Field(default=None, min_length=1, max_length=10000)
    nearby_landmarks: list[str] | None = None
    available_configurations: list[str] | None = None
    price_range_info: str | None = Field(default=None, max_length=255)
    amenities: list[str] | None = None
    floor_plan_details: str | None = Field(default=None, max_length=5000)
    possession_timeline: str | None = Field(default=None, max_length=255)
    rera_registration_number: str | None = Field(default=None, max_length=150)
    payment_plans: str | None = Field(default=None, max_length=5000)
    faqs: list[FAQItem] | None = None
    metadata_json: dict[str, Any] | None = None
    version: int | None = Field(default=None, ge=1)
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    source_reference: str | None = Field(default=None, max_length=500)
    supersedes_id: uuid.UUID | None = None
    is_active: bool | None = None

    @field_validator("category", mode="before")
    @classmethod
    def _normalize_category(cls, value: Any) -> Any:
        if value is None:
            return None
        return _normalize_enum_str(value)

    @model_validator(mode="after")
    def _validate_effective_window(self) -> "ProjectKnowledgeUpdate":
        self.effective_from = _normalize_utc(self.effective_from)
        self.effective_until = _normalize_utc(self.effective_until)
        if (
            self.effective_from is not None
            and self.effective_until is not None
            and self.effective_until <= self.effective_from
        ):
            raise ValueError("effective_until must be later than effective_from.")
        return self


class ProjectKnowledgeResponse(BaseModel):
    """Project knowledge document response."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    project_id: uuid.UUID
    category: KnowledgeCategory
    title: str
    content: str
    nearby_landmarks: list[str] | None
    available_configurations: list[str] | None
    price_range_info: str | None
    amenities: list[str] | None
    floor_plan_details: str | None
    possession_timeline: str | None
    rera_registration_number: str | None
    payment_plans: str | None
    faqs: list[dict[str, str]] | None
    metadata_json: dict[str, Any] | None
    version: int
    effective_from: datetime | None
    effective_until: datetime | None
    source_reference: str | None
    supersedes_id: uuid.UUID | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class KnowledgeConflictCandidate(BaseModel):
    """Conflicting candidate value reported during integrity evaluation."""

    entry_id: str
    version: int | None = None
    source_reference: str | None = None
    value: str


class ProjectKnowledgeIntegrityResponse(BaseModel):
    """Project knowledge audit snapshot exposing conflicts and missing verified fields."""

    project_id: uuid.UUID
    active_entries_count: int
    conflicted_fields: list[str]
    missing_fields: list[str]
    conflicts: dict[str, list[KnowledgeConflictCandidate]]
    last_updated_at: datetime | None = None
