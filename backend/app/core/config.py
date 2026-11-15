"""
Application settings loaded from environment variables and .env file.
"""

import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_WEAK_SECRET_PREFIXES = (
    "change-me",
    "generate-a-strong",
    "your-",
    "secret",
    "password",
    "dev-",
    "test-",
)
_BACKEND_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """
    Central configuration. All values come from environment variables
    or a .env file in the backend/ directory. Never hardcode secrets.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", str(_BACKEND_ENV_PATH)),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ── Application ──────────────────────────────────────────────────
    APP_NAME: str = "RealEstateAI"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # ── Database ─────────────────────────────────────────────────────
    DATABASE_URL: str

    # ── JWT ───────────────────────────────────────────────────────────
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ── CORS ──────────────────────────────────────────────────────────
    CORS_ORIGINS: str = "http://localhost:3000"

    # ── Server ────────────────────────────────────────────────────────
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # ── AI / LLM Provider ─────────────────────────────────────────────
    # Supported values: "openai_compatible", "openai", "gemini"
    LLM_PROVIDER: str = "openai_compatible"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_TIMEOUT_SECONDS: float = 30.0
    LLM_MAX_RETRIES: int = 2
    LLM_INPUT_COST_PER_1M_USD: float | None = None
    LLM_OUTPUT_COST_PER_1M_USD: float | None = None

    # ── Conversation Guardrails ───────────────────────────────────────
    CONVERSATION_DEFAULT_MAX_TURNS: int = 25
    CONVERSATION_DEFAULT_MAX_DURATION_SECONDS: int = 600

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a list."""
        return [
            origin.strip()
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]

    @model_validator(mode="after")
    def _validate_production_security(self) -> "Settings":
        """Enforce safe configuration defaults in production deployments."""
        self.ENVIRONMENT = (self.ENVIRONMENT or "development").strip().lower()
        if self.ENVIRONMENT == "production":
            if self.DEBUG:
                raise ValueError("DEBUG must be False in production.")
            secret = self.JWT_SECRET_KEY.strip()
            if len(secret) < 32 or secret.lower().startswith(_WEAK_SECRET_PREFIXES):
                raise ValueError(
                    "JWT_SECRET_KEY must be at least 32 characters and not a placeholder in production."
                )
            if "*" in self.cors_origins_list:
                raise ValueError("CORS_ORIGINS cannot contain '*' in production.")
        return self


settings = Settings()

_PLACEHOLDER_LLM_KEY_MARKERS = (
    "your-",
    "your_",
    "change-me",
    "change_me",
    "placeholder",
    "replace-me",
    "replace_me",
    "example",
    "todo",
)


def has_valid_live_llm_api_key(app_settings: Settings | None = None) -> bool:
    """Return True only when a non-empty, non-placeholder LLM_API_KEY is configured."""
    cfg = app_settings or settings
    raw = (
        cfg.LLM_API_KEY
        or ("" if app_settings is not None else os.getenv("LLM_API_KEY", ""))
    ).strip()
    if len(raw) < 12 or raw.startswith(("<", "[")):
        return False
    lowered = raw.lower()
    return not any(marker in lowered for marker in _PLACEHOLDER_LLM_KEY_MARKERS)


def resolve_test_database_url(
    base_url: str | None = None,
    *,
    default_db_name: str = "ai_call_agent_test",
) -> str:
    """
    Resolve an isolated *_test PostgreSQL URL from TEST_DATABASE_URL env var
    or by swapping the database path on the configured DATABASE_URL.
    """
    env_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if env_url:
        candidate = env_url
    else:
        source_url = (base_url or settings.DATABASE_URL).strip()
        parts = urlsplit(source_url)
        candidate = urlunsplit(
            (
                parts.scheme,
                parts.netloc,
                f"/{default_db_name}",
                parts.query,
                parts.fragment,
            )
        )
    db_name = urlsplit(candidate).path.lstrip("/")
    if not db_name.endswith("_test"):
        raise RuntimeError(
            f"Refusing to run destructive test setup against non-test database '{db_name}'."
        )
    return candidate
