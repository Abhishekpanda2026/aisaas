"""
Organisation-related request and response schemas.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.organisation_member import OrgRole


# ── Requests ─────────────────────────────────────────────────────────


class OrganisationUpdate(BaseModel):
    """Partial update for an organisation."""

    name: str | None = Field(None, min_length=1, max_length=255)
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=50)


class AddMemberRequest(BaseModel):
    """
    Add an existing user to the organisation, or create a new user account
    for the organisation when full_name and password are provided.
    """

    email: EmailStr
    role: OrgRole = OrgRole.SALESPERSON
    full_name: str | None = Field(None, min_length=1, max_length=255)
    password: str | None = Field(None, min_length=8, max_length=128)


# ── Responses ────────────────────────────────────────────────────────


class OrganisationResponse(BaseModel):
    """Organisation details."""

    id: uuid.UUID
    name: str
    email: str | None
    phone: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MemberUserBrief(BaseModel):
    """Brief user info nested inside a membership response."""

    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class MemberResponse(BaseModel):
    """Organisation membership with nested user details."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    role: OrgRole
    created_at: datetime
    user: MemberUserBrief

    model_config = ConfigDict(from_attributes=True)
