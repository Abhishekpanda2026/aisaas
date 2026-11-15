import httpx
import pytest

from app.core.config import Settings
from app.integrations.llm import (
    AIConfigurationError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
    BaseLLMProvider,
    LLMGenerationRequest,
    LLMMessage,
    OpenAICompatibleLLMProvider,
    redact_secrets,
)
from app.integrations.llm.factory import build_llm_provider


@pytest.mark.asyncio
async def test_openai_compatible_provider_parses_json_and_fences():
    """Verify BaseLLMProvider interface and code-fence JSON parsing."""

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer sk-test-secret-12345"
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [
                    {
                        "message": {
                            "content": '```json\n{"reply": "Namaste! How can I help?", "confidence_score": 0.92}\n```'
                        }
                    }
                ],
                "usage": {"prompt_tokens": 110, "completion_tokens": 25},
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as mock_client:
        provider: BaseLLMProvider = OpenAICompatibleLLMProvider(
            provider_name="openai",
            api_key="sk-test-secret-12345",
            base_url="https://api.openai.com/v1",
            default_model="gpt-4o-mini",
            http_client=mock_client,
        )
        result = await provider.generate(
            LLMGenerationRequest(
                messages=[LLMMessage(role="user", content="Hi")]
            )
        )

    assert result.provider == "openai"
    assert result.model == "gpt-4o-mini"
    assert result.structured_data == {
        "reply": "Namaste! How can I help?",
        "confidence_score": 0.92,
    }
    assert result.prompt_tokens == 110
    assert result.completion_tokens == 25


@pytest.mark.asyncio
async def test_provider_missing_api_key_raises_config_error():
    """Missing API key raises AIConfigurationError instead of calling network."""
    provider = OpenAICompatibleLLMProvider(
        provider_name="openai_compatible",
        api_key="",
        base_url="https://api.openai.com/v1",
        default_model="gpt-4o-mini",
    )
    with pytest.raises(AIConfigurationError):
        await provider.generate(
            LLMGenerationRequest(
                messages=[LLMMessage(role="user", content="Hello")]
            )
        )


@pytest.mark.asyncio
async def test_provider_handles_rate_limit_retries_and_timeout():
    """Verify HTTP 429 retries, AIRateLimitError, and AITimeoutError handling."""
    calls = {"count": 0}

    async def rate_limit_then_ok(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(
                429, headers={"Retry-After": "0"}, text="Rate limited"
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"reply": "Recovered"}'}}],
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(rate_limit_then_ok)
    ) as client_ok:
        provider = OpenAICompatibleLLMProvider(
            api_key="sk-secret-abc123",
            base_url="https://api.openai.com/v1",
            default_model="gpt-4o-mini",
            max_retries=1,
            retry_delay_seconds=0.0,
            http_client=client_ok,
        )
        res = await provider.generate(
            LLMGenerationRequest(
                messages=[LLMMessage(role="user", content="Test")]
            )
        )
        assert res.structured_data == {"reply": "Recovered"}
        assert calls["count"] == 2

    async def always_rate_limited(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="Too many requests for sk-secret-abc123")

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(always_rate_limited)
    ) as client_429:
        provider_429 = OpenAICompatibleLLMProvider(
            api_key="sk-secret-abc123",
            base_url="https://api.openai.com/v1",
            default_model="gpt-4o-mini",
            max_retries=1,
            retry_delay_seconds=0.0,
            http_client=client_429,
        )
        with pytest.raises(AIRateLimitError) as exc_info:
            await provider_429.generate(
                LLMGenerationRequest(
                    messages=[LLMMessage(role="user", content="Test")]
                )
            )
        assert "sk-secret-abc123" not in str(exc_info.value)

    async def always_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(always_timeout)
    ) as client_to:
        provider_to = OpenAICompatibleLLMProvider(
            api_key="AIzaSyDummySecret99999",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            default_model="gemini-2.0-flash",
            max_retries=1,
            retry_delay_seconds=0.0,
            http_client=client_to,
        )
        with pytest.raises(AITimeoutError):
            await provider_to.generate(
                LLMGenerationRequest(
                    messages=[LLMMessage(role="user", content="Test")]
                )
            )


@pytest.mark.asyncio
async def test_factory_and_secret_redaction():
    """Verify provider factory resolution (OpenAI/Gemini/Unsupported) and redaction."""
    cfg_gemini = Settings(
        DATABASE_URL="postgresql+asyncpg://u:p@localhost:5432/db",
        JWT_SECRET_KEY="jwt-secret-key-very-long",
        LLM_PROVIDER="gemini",
        LLM_API_KEY="AIzaSySecretToken12345678",
    )
    gemini_provider = build_llm_provider(cfg_gemini)
    assert gemini_provider.provider_name == "gemini"
    assert isinstance(gemini_provider, OpenAICompatibleLLMProvider)
    assert "generativelanguage.googleapis.com" in gemini_provider.base_url
    assert gemini_provider.default_model == "gemini-2.0-flash"

    cfg_bad = Settings(
        DATABASE_URL="postgresql+asyncpg://u:p@localhost:5432/db",
        JWT_SECRET_KEY="jwt-secret-key-very-long",
        LLM_PROVIDER="unknown_vendor",
        LLM_API_KEY="",
    )
    bad_provider = build_llm_provider(cfg_bad)
    with pytest.raises(AIProviderError):
        await bad_provider.generate(
            LLMGenerationRequest(
                messages=[LLMMessage(role="user", content="hi")]
            )
        )

    scrubbed = redact_secrets(
        "Failed auth Bearer my-secret-token and key sk-live1234567890 with AIzaSyRealKey99999"
    )
    assert "my-secret-token" not in scrubbed
    assert "sk-live1234567890" not in scrubbed
    assert "AIzaSyRealKey99999" not in scrubbed
