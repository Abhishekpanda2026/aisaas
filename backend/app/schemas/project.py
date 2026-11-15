"""
Project-related request and response schemas.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.project import ProjectStatus, PropertyType


def _normalize_enum_str(value: Any) -> Any:
    """Normalize string enum inputs such as 'Apartment' -> 'apartment'."""
    if isinstance(value, str):
        return value.strip().lower().replace(" ", "_")
    return value


class ProjectCreate(BaseModel):
    """Request payload for creating a real estate project."""

    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    property_type: PropertyType = PropertyType.APARTMENT
    location: str = Field(min_length=1, max_length=255)
    starting_price: Decimal | None = Field(None, ge=0)
    maximum_price: Decimal | None = Field(None, ge=0)
    status: ProjectStatus = ProjectStatus.ACTIVE

    @field_validator("property_type", "status", mode="before")
    @classmethod
    def _normalize_enums(cls, value: Any) -> Any:
        return _normalize_enum_str(value)

    @model_validator(mode="after")
    def _validate_price_range(self) -> "ProjectCreate":
        if (
            self.starting_price is not None
            and self.maximum_price is not None
            and self.maximum_price < self.starting_price
        ):
            raise ValueError(
                "maximum_price must be greater than or equal to starting_price."
            )
        return self


class ProjectUpdate(BaseModel):
    """Partial update payload for an existing project."""

    name: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = None
    property_type: PropertyType | None = None
    location: str | None = Field(None, min_length=1, max_length=255)
    starting_price: Decimal | None = Field(None, ge=0)
    maximum_price: Decimal | None = Field(None, ge=0)
    status: ProjectStatus | None = None
    is_archived: bool | None = None

    @field_validator("property_type", "status", mode="before")
    @classmethod
    def _normalize_enums(cls, value: Any) -> Any:
        if value is None:
            return None
        return _normalize_enum_str(value)

    @model_validator(mode="after")
    def _validate_price_range(self) -> "ProjectUpdate":
        if (
            self.starting_price is not None
            and self.maximum_price is not None
            and self.maximum_price < self.starting_price
        ):
            raise ValueError(
                "maximum_price must be greater than or equal to starting_price."
            )
        return self


class ProjectResponse(BaseModel):
    """Project details response."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    name: str
    description: str | None
    property_type: PropertyType
    location: str
    starting_price: Decimal | None
    maximum_price: Decimal | None
    status: ProjectStatus
    is_archived: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
