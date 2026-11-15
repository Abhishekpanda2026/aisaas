"""
Pydantic schemas for structured Lead Qualification records and transparent scoring.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.project import PropertyType
from app.models.qualification import (
    InterestLevel,
    PurchasePurpose,
    QualificationCategory,
)
from app.schemas.project import _normalize_enum_str


class LeadQualificationUpdate(BaseModel):
    """Manual update payload for lead qualification details."""

    customer_name: str | None = Field(default=None, min_length=1, max_length=255)
    preferred_language: str | None = Field(default=None, max_length=50)
    budget_min: Decimal | None = Field(default=None, ge=0)
    budget_max: Decimal | None = Field(default=None, ge=0)
    budget_range_text: str | None = Field(default=None, max_length=150)
    preferred_location: str | None = Field(default=None, max_length=255)
    property_type: PropertyType | None = None
    preferred_configuration: str | None = Field(default=None, max_length=100)
    purpose: PurchasePurpose | None = None
    purchase_timeline: str | None = Field(default=None, max_length=100)
    preferred_project_id: uuid.UUID | None = None
    preferred_project_name: str | None = Field(default=None, max_length=255)
    financing_requirements: str | None = Field(default=None, max_length=255)
    important_preferences: list[str] | None = None
    questions_or_concerns: list[str] | None = None
    objections_raised: list[str] | None = None
    interest_level: InterestLevel | None = None
    site_visit_interested: bool | None = None
    do_not_contact: bool | None = None
    callback_requested: bool | None = None
    category: QualificationCategory | None = None
    category_reasoning: str | None = Field(default=None, max_length=1000)

    @field_validator(
        "property_type",
        "purpose",
        "interest_level",
        "category",
        mode="before",
    )
    @classmethod
    def _normalize_enums(cls, value: Any) -> Any:
        if value is None:
            return None
        return _normalize_enum_str(value)

    @field_validator("preferred_language")
    @classmethod
    def _normalize_language(cls, value: str | None) -> str | None:
        if value is None:
            return None
        norm = value.strip().lower()
        return norm or None

    @model_validator(mode="after")
    def _validate_budget_range(self) -> "LeadQualificationUpdate":
        if (
            self.budget_min is not None
            and self.budget_max is not None
            and self.budget_max < self.budget_min
        ):
            raise ValueError(
                "budget_max must be greater than or equal to budget_min."
            )
        return self


class LeadQualificationResponse(BaseModel):
    """Structured lead qualification response including transparent scoring breakdown."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    lead_id: uuid.UUID
    latest_conversation_id: uuid.UUID | None
    preferred_project_id: uuid.UUID | None
    customer_name: str | None
    preferred_language: str | None
    budget_min: Decimal | None
    budget_max: Decimal | None
    budget_range_text: str | None
    preferred_location: str | None
    property_type: PropertyType | None
    preferred_configuration: str | None
    purpose: PurchasePurpose | None
    purchase_timeline: str | None
    preferred_project_name: str | None
    financing_requirements: str | None
    important_preferences: list[str]
    questions_or_concerns: list[str]
    objections_raised: list[str]
    interest_level: InterestLevel | None
    site_visit_interested: bool
    do_not_contact: bool
    callback_requested: bool
    qualification_score: int
    score_breakdown: dict[str, Any]
    category: QualificationCategory
    category_reasoning: str
    original_lead_snapshot: dict[str, Any]
    change_history: list[dict[str, Any]]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
