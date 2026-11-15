"""
Common abstract interface and data contracts for LLM providers.
Business logic interacts strictly with BaseLLMProvider rather than vendor APIs.
"""

import json
import re
from abc import ABC, abstractmethod
from typing import Any, Literal

from pydantic import BaseModel, Field

_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


class LLMMessage(BaseModel):
    """Single chat message passed to an LLM provider."""

    role: Literal["system", "user", "assistant"]
    content: str


class LLMGenerationRequest(BaseModel):
    """Provider-agnostic generation parameters."""

    messages: list[LLMMessage] = Field(min_length=1)
    model: str | None = None
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1200, ge=1, le=8192)
    json_mode: bool = True


class LLMGenerationResult(BaseModel):
    """Normalized LLM output returned to application services."""

    raw_text: str
    structured_data: dict[str, Any] | None = None
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: float = 0.0
    retry_count: int = 0
    invalid_structured_output: bool = False


def extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """
    Parse a JSON object from model output, handling optional markdown fences
    or leading/trailing conversational wrappers safely.
    """
    if not raw_text:
        return None

    candidate = raw_text.strip()
    fence_match = _CODE_FENCE_RE.match(candidate)
    if fence_match:
        candidate = fence_match.group(1).strip()

    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = candidate.find("{")
    end = candidate.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(candidate[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return None

    return None


class BaseLLMProvider(ABC):
    """Abstract contract for pluggable LLM backends."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Identifier of the configured provider backend."""

    @abstractmethod
    async def generate(
        self, request: LLMGenerationRequest
    ) -> LLMGenerationResult:
        """Execute an async text/structured generation request."""
