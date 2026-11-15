"""
Pydantic schemas for AI Agent configuration and lifecycle management.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.agent_config import (
    DEFAULT_FALLBACK_RESPONSE,
    DEFAULT_QUALIFICATION_WEIGHTS,
)


def _normalize_languages(langs: list[str]) -> list[str]:
    """Normalize supported language identifiers while preserving order and uniqueness."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for lang in langs:
        norm = lang.strip().lower()
        if not norm:
            raise ValueError("Language names must not be empty.")
        if norm not in seen:
            seen.add(norm)
            cleaned.append(norm)
    if not cleaned:
        raise ValueError("At least one supported language must be configured.")
    return cleaned


def _validate_weights(weights: dict[str, int]) -> dict[str, int]:
    """Ensure qualification weights are non-negative integers with positive total."""
    if not weights:
        raise ValueError("qualification_weights must not be empty.")
    cleaned: dict[str, int] = {}
    for k, v in weights.items():
        key = k.strip().lower()
        if not key:
            raise ValueError("Weight key cannot be empty.")
        if v < 0:
            raise ValueError(f"Weight for '{key}' cannot be negative.")
        cleaned[key] = int(v)
    if sum(cleaned.values()) <= 0:
        raise ValueError("Sum of qualification_weights must be greater than zero.")
    return cleaned


class FAQItem(BaseModel):
    """Structured Q&A entry for agent or project knowledge."""

    question: str = Field(min_length=1, max_length=500)
    answer: str = Field(min_length=1, max_length=2000)


class AgentCreate(BaseModel):
    """Payload to create an AI voice agent configuration."""

    name: str = Field(min_length=1, max_length=150)
    project_id: uuid.UUID | None = None
    supported_languages: list[str] = Field(
        default_factory=lambda: ["english", "hindi", "hinglish"]
    )
    default_language: str | None = Field(default=None, max_length=50)
    personality_tone: str = Field(
        default="polite, warm, consultative, respectful Indian real estate advisor",
        min_length=1,
        max_length=255,
    )
    welcome_message: str | None = Field(default=None, max_length=2000)
    business_introduction: str | None = Field(default=None, max_length=2000)
    qualification_questions: list[str] = Field(default_factory=list)
    call_objectives: list[str] = Field(default_factory=list)
    faqs: list[FAQItem] = Field(default_factory=list)
    fallback_response: str = Field(
        default=DEFAULT_FALLBACK_RESPONSE,
        min_length=1,
        max_length=2000,
    )
    human_handoff_instructions: str | None = Field(
        default=None, max_length=2000
    )
    qualification_weights: dict[str, int] = Field(
        default_factory=lambda: dict(DEFAULT_QUALIFICATION_WEIGHTS)
    )
    max_duration_seconds: int = Field(default=600, ge=30, le=3600)
    max_turns: int = Field(default=25, ge=2, le=100)
    is_active: bool = True

    @field_validator("supported_languages")
    @classmethod
    def _check_languages(cls, value: list[str]) -> list[str]:
        return _normalize_languages(value)

    @field_validator("default_language")
    @classmethod
    def _check_default_language(cls, value: str | None) -> str | None:
        if value is None:
            return None
        norm = value.strip().lower()
        return norm or None

    @field_validator("qualification_weights")
    @classmethod
    def _check_weights(cls, value: dict[str, int]) -> dict[str, int]:
        return _validate_weights(value)


class AgentUpdate(BaseModel):
    """Partial update payload for an AI agent configuration."""

    name: str | None = Field(default=None, min_length=1, max_length=150)
    project_id: uuid.UUID | None = None
    supported_languages: list[str] | None = None
    default_language: str | None = Field(default=None, max_length=50)
    personality_tone: str | None = Field(default=None, min_length=1, max_length=255)
    welcome_message: str | None = Field(default=None, max_length=2000)
    business_introduction: str | None = Field(default=None, max_length=2000)
    qualification_questions: list[str] | None = None
    call_objectives: list[str] | None = None
    faqs: list[FAQItem] | None = None
    fallback_response: str | None = Field(default=None, min_length=1, max_length=2000)
    human_handoff_instructions: str | None = Field(
        default=None, max_length=2000
    )
    qualification_weights: dict[str, int] | None = None
    max_duration_seconds: int | None = Field(default=None, ge=30, le=3600)
    max_turns: int | None = Field(default=None, ge=2, le=100)
    is_active: bool | None = None

    @field_validator("supported_languages")
    @classmethod
    def _check_languages(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _normalize_languages(value)

    @field_validator("default_language")
    @classmethod
    def _check_default_language(cls, value: str | None) -> str | None:
        if value is None:
            return None
        norm = value.strip().lower()
        return norm or None

    @field_validator("qualification_weights")
    @classmethod
    def _check_weights(
        cls, value: dict[str, int] | None
    ) -> dict[str, int] | None:
        if value is None:
            return None
        return _validate_weights(value)


class AgentResponse(BaseModel):
    """Serialized AI agent configuration response."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    project_id: uuid.UUID | None
    name: str
    supported_languages: list[str]
    default_language: str | None
    personality_tone: str
    welcome_message: str | None
    business_introduction: str | None
    qualification_questions: list[str]
    call_objectives: list[str]
    faqs: list[dict[str, str]]
    fallback_response: str
    human_handoff_instructions: str | None
    qualification_weights: dict[str, int]
    max_duration_seconds: int
    max_turns: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
