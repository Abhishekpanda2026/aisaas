"""
Lead, assignment, activity, and note request/response schemas.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.models.lead import LeadStatus
from app.models.lead_activity import ActivityType
from app.models.project import PropertyType
from app.schemas.project import _normalize_enum_str
from app.utils.phone import normalize_phone


class LeadCreate(BaseModel):
    """Request payload for creating a new lead."""

    full_name: str = Field(min_length=1, max_length=255)
    phone: str = Field(min_length=10, max_length=30)
    email: EmailStr | None = None
    project_id: uuid.UUID | None = None
    source: str | None = Field(None, max_length=100)
    budget_min: Decimal | None = Field(None, ge=0)
    budget_max: Decimal | None = Field(None, ge=0)
    preferred_location: str | None = Field(None, max_length=255)
    property_type: PropertyType | None = None
    preferred_configuration: str | None = Field(None, max_length=100)
    purchase_timeline: str | None = Field(None, max_length=100)
    status: LeadStatus = LeadStatus.NEW
    assigned_user_id: uuid.UUID | None = None
    notes: str | None = None

    @field_validator("phone")
    @classmethod
    def _validate_and_normalize_phone(cls, value: str) -> str:
        return normalize_phone(value)

    @field_validator("property_type", "status", mode="before")
    @classmethod
    def _normalize_enums(cls, value: Any) -> Any:
        if value is None:
            return None
        return _normalize_enum_str(value)

    @model_validator(mode="after")
    def _validate_budget_range(self) -> "LeadCreate":
        if (
            self.budget_min is not None
            and self.budget_max is not None
            and self.budget_max < self.budget_min
        ):
            raise ValueError(
                "budget_max must be greater than or equal to budget_min."
            )
        return self


class LeadUpdate(BaseModel):
    """Partial update payload for an existing lead."""

    full_name: str | None = Field(None, min_length=1, max_length=255)
    phone: str | None = Field(None, min_length=10, max_length=30)
    email: EmailStr | None = None
    project_id: uuid.UUID | None = None
    source: str | None = Field(None, max_length=100)
    budget_min: Decimal | None = Field(None, ge=0)
    budget_max: Decimal | None = Field(None, ge=0)
    preferred_location: str | None = Field(None, max_length=255)
    property_type: PropertyType | None = None
    preferred_configuration: str | None = Field(None, max_length=100)
    purchase_timeline: str | None = Field(None, max_length=100)
    status: LeadStatus | None = None
    assigned_user_id: uuid.UUID | None = None
    notes: str | None = None

    @field_validator("phone")
    @classmethod
    def _validate_and_normalize_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_phone(value)

    @field_validator("property_type", "status", mode="before")
    @classmethod
    def _normalize_enums(cls, value: Any) -> Any:
        if value is None:
            return None
        return _normalize_enum_str(value)

    @model_validator(mode="after")
    def _validate_budget_range(self) -> "LeadUpdate":
        if (
            self.budget_min is not None
            and self.budget_max is not None
            and self.budget_max < self.budget_min
        ):
            raise ValueError(
                "budget_max must be greater than or equal to budget_min."
            )
        return self


class LeadAssignRequest(BaseModel):
    """Assign or reassign a lead to an organisation member."""

    assigned_user_id: uuid.UUID


class LeadResponse(BaseModel):
    """Lead details response."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    project_id: uuid.UUID | None
    assigned_user_id: uuid.UUID | None
    full_name: str
    phone: str
    email: str | None
    source: str | None
    budget_min: Decimal | None
    budget_max: Decimal | None
    preferred_location: str | None
    property_type: PropertyType | None
    preferred_configuration: str | None
    purchase_timeline: str | None
    status: LeadStatus
    notes: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LeadActivityCreate(BaseModel):
    """Manual activity record payload."""

    activity_type: ActivityType = ActivityType.CUSTOM
    description: str = Field(min_length=1, max_length=2000)

    @field_validator("activity_type", mode="before")
    @classmethod
    def _normalize_activity_type(cls, value: Any) -> Any:
        return _normalize_enum_str(value)


class LeadActivityResponse(BaseModel):
    """Lead activity timeline entry."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    lead_id: uuid.UUID
    user_id: uuid.UUID | None
    activity_type: ActivityType
    description: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LeadNoteCreate(BaseModel):
    """Request payload for adding a note to a lead."""

    content: str = Field(min_length=1, max_length=5000)


class LeadNoteResponse(BaseModel):
    """Lead note entry."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    lead_id: uuid.UUID
    user_id: uuid.UUID
    content: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
