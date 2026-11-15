"""
Factory and FastAPI dependency for resolving the configured LLM provider.
"""

from app.core.config import Settings, settings
from app.integrations.llm.base import (
    BaseLLMProvider,
    LLMGenerationRequest,
    LLMGenerationResult,
)
from app.integrations.llm.exceptions import AIConfigurationError
from app.integrations.llm.openai_compatible import OpenAICompatibleLLMProvider

_DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
_DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
_DEFAULT_GEMINI_BASE_URL = (
    "https://generativelanguage.googleapis.com/v1beta/openai"
)
_DEFAULT_GEMINI_MODEL = "gemini-2.0-flash"


class _UnsupportedLLMProvider(BaseLLMProvider):
    """Fallback wrapper that raises AIConfigurationError cleanly on generate()."""

    def __init__(self, provider_name: str) -> None:
        self._provider = provider_name

    @property
    def provider_name(self) -> str:
        return self._provider

    async def generate(
        self, request: LLMGenerationRequest
    ) -> LLMGenerationResult:
        raise AIConfigurationError(
            f"Unsupported LLM_PROVIDER '{self._provider}'. "
            "Supported values: openai_compatible, openai, gemini.",
            provider=self._provider,
        )


def build_llm_provider(app_settings: Settings | None = None) -> BaseLLMProvider:
    """Construct a BaseLLMProvider instance from application settings."""
    cfg = app_settings or settings
    provider = (cfg.LLM_PROVIDER or "openai_compatible").strip().lower()

    if provider in ("openai_compatible", "openai"):
        return OpenAICompatibleLLMProvider(
            provider_name=provider,
            api_key=cfg.LLM_API_KEY,
            base_url=cfg.LLM_BASE_URL or _DEFAULT_OPENAI_BASE_URL,
            default_model=cfg.LLM_MODEL or _DEFAULT_OPENAI_MODEL,
            timeout_seconds=cfg.LLM_TIMEOUT_SECONDS,
            max_retries=cfg.LLM_MAX_RETRIES,
        )

    if provider == "gemini":
        base_url = (
            _DEFAULT_GEMINI_BASE_URL
            if cfg.LLM_BASE_URL.rstrip("/") == _DEFAULT_OPENAI_BASE_URL
            else cfg.LLM_BASE_URL
        )
        model = (
            _DEFAULT_GEMINI_MODEL
            if cfg.LLM_MODEL == _DEFAULT_OPENAI_MODEL
            else cfg.LLM_MODEL
        )
        return OpenAICompatibleLLMProvider(
            provider_name="gemini",
            api_key=cfg.LLM_API_KEY,
            base_url=base_url,
            default_model=model,
            timeout_seconds=cfg.LLM_TIMEOUT_SECONDS,
            max_retries=cfg.LLM_MAX_RETRIES,
        )

    return _UnsupportedLLMProvider(provider)


def get_llm_provider() -> BaseLLMProvider:
    """FastAPI dependency returning the active LLM provider."""
    return build_llm_provider(settings)
