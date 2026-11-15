"""
AI provider exceptions and secret-redaction helpers.
Never allow API keys, bearer tokens, or credentials to appear in logs or errors.
"""

import re
from typing import Iterable
from urllib.parse import unquote, urlsplit

from app.core.config import settings

_BEARER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-+=/:]+", re.IGNORECASE)
_SK_PATTERN = re.compile(r"\bsk-[A-Za-z0-9_\-]{6,}")
_AIZA_PATTERN = re.compile(r"\bAIza[0-9A-Za-z\-_]{8,}")
_KEY_PARAM_PATTERN = re.compile(
    r"((?:api_?key|secret|token|authorization|password)\s*[=:]\s*)([^\s,;\"']+)",
    re.IGNORECASE,
)
_DSN_CRED_PATTERN = re.compile(
    r"((?:postgresql|postgres)(?:\+[a-z0-9_]+)?://[^:/@\s]+:)([^@\s]+)(@)",
    re.IGNORECASE,
)


def redact_secrets(
    text: str,
    extra_secrets: Iterable[str] | None = None,
) -> str:
    """Scrub API keys, DSN credentials, bearer tokens, and configured secrets from text."""
    if not text:
        return ""

    sanitized = _DSN_CRED_PATTERN.sub(r"\1[REDACTED]\3", text)
    secrets_to_scrub: list[str] = []
    if settings.LLM_API_KEY:
        secrets_to_scrub.append(settings.LLM_API_KEY)
    if settings.JWT_SECRET_KEY:
        secrets_to_scrub.append(settings.JWT_SECRET_KEY)
    if settings.DATABASE_URL:
        try:
            parsed = urlsplit(settings.DATABASE_URL)
            if parsed.password:
                secrets_to_scrub.append(parsed.password)
                secrets_to_scrub.append(unquote(parsed.password))
        except ValueError:
            pass
    if extra_secrets:
        secrets_to_scrub.extend(s for s in extra_secrets if s)

    for secret in secrets_to_scrub:
        if len(secret) >= 6 and secret in sanitized:
            sanitized = sanitized.replace(secret, "[REDACTED]")

    sanitized = _BEARER_PATTERN.sub(r"\1[REDACTED]", sanitized)
    sanitized = _SK_PATTERN.sub("[REDACTED_KEY]", sanitized)
    sanitized = _AIZA_PATTERN.sub("[REDACTED_KEY]", sanitized)
    sanitized = _KEY_PARAM_PATTERN.sub(r"\1[REDACTED]", sanitized)
    return sanitized


class AIProviderError(Exception):
    """Base exception for all external LLM provider failures."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        code: str = "ai_provider_error",
        retryable: bool = False,
        extra_secrets: Iterable[str] | None = None,
    ) -> None:
        safe_message = redact_secrets(message, extra_secrets=extra_secrets)
        super().__init__(safe_message)
        self.message = safe_message
        self.provider = provider
        self.code = code
        self.retryable = retryable


class AIConfigurationError(AIProviderError):
    """Raised when AI provider settings or API keys are missing or invalid."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        extra_secrets: Iterable[str] | None = None,
    ) -> None:
        super().__init__(
            message,
            provider=provider,
            code="ai_configuration_error",
            retryable=False,
            extra_secrets=extra_secrets,
        )


class AITimeoutError(AIProviderError):
    """Raised when an AI provider request exceeds configured timeout."""

    def __init__(
        self,
        message: str = "AI provider request timed out.",
        *,
        provider: str = "unknown",
        extra_secrets: Iterable[str] | None = None,
    ) -> None:
        super().__init__(
            message,
            provider=provider,
            code="ai_timeout",
            retryable=True,
            extra_secrets=extra_secrets,
        )


class AIRateLimitError(AIProviderError):
    """Raised when an AI provider enforces rate limits (HTTP 429)."""

    def __init__(
        self,
        message: str = "AI provider rate limit exceeded.",
        *,
        provider: str = "unknown",
        retry_after: float | None = None,
        extra_secrets: Iterable[str] | None = None,
    ) -> None:
        super().__init__(
            message,
            provider=provider,
            code="ai_rate_limited",
            retryable=True,
            extra_secrets=extra_secrets,
        )
        self.retry_after = retry_after
