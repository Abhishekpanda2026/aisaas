"""
AI Reliability, Telemetry, Failure Handling, Secret Scrubbing, and Optional
Live Provider QA Test Suite.

By default runs 100% deterministically with mocked transports (zero paid API credits).
Set RUN_LIVE_LLM_QA=1 and LLM_API_KEY in environment to include the live test.
"""

import json
import os

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import has_valid_live_llm_api_key, settings
from app.integrations.llm.base import LLMGenerationRequest, LLMMessage
from app.integrations.llm.exceptions import (
    AIRateLimitError,
    AITimeoutError,
    redact_secrets,
)
from app.integrations.llm.factory import build_llm_provider, get_llm_provider
from app.integrations.llm.openai_compatible import OpenAICompatibleLLMProvider
from app.main import app
from tests.qa.evaluator import InstrumentedQAProvider
from tests.qa.sunrise_fixtures import (
    create_fictional_lead,
    seed_sunrise_developers_qa_env,
)


@pytest.mark.asyncio
async def test_reliability_telemetry_retry_rate_limit_timeout_and_secret_scrubbing():
    """Verify retry_count, latency_ms, invalid_structured_output, 429/timeout, and secret redaction."""
    secret_key = "sk-test-qa-secret-token-987654"

    # 1. Transient 429 -> recovers cleanly on retry #1 and records retry_count=1 & latency_ms
    calls = 0

    def handler_retry_then_ok(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "0"},
                json={"error": {"message": f"Rate limited for key {secret_key}"}},
            )
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini-qa",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "reply": "Sunrise Residency 2BHK starts at INR 45 Lakhs.",
                                    "detected_language": "english",
                                    "identity_confirmed": True,
                                    "convenient_time_confirmed": True,
                                    "extracted_qualification": {},
                                    "confidence_score": 0.9,
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 111, "completion_tokens": 29},
            },
        )

    transport = httpx.MockTransport(handler_retry_then_ok)
    async with httpx.AsyncClient(transport=transport) as http_client:
        provider = OpenAICompatibleLLMProvider(
            provider_name="openai_compatible",
            api_key=secret_key,
            base_url="https://api.example.test/v1",
            default_model="gpt-4o-mini",
            max_retries=2,
            retry_delay_seconds=0.0,
            http_client=http_client,
        )
        res = await provider.generate(
            LLMGenerationRequest(
                messages=[LLMMessage(role="user", content="2BHK price?")]
            )
        )
        assert res.provider == "openai_compatible"
        assert res.model == "gpt-4o-mini-qa"
        assert res.prompt_tokens == 111
        assert res.completion_tokens == 29
        assert res.latency_ms > 0.0
        assert res.retry_count == 1
        assert res.invalid_structured_output is False

    # 2. Invalid non-JSON output flags invalid_structured_output=True cleanly
    def handler_bad_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini-qa",
                "choices": [{"message": {"content": "NOT_JSON_RESPONSE {broken"}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 10},
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler_bad_json)
    ) as http_client:
        provider_bad = OpenAICompatibleLLMProvider(
            api_key=secret_key,
            base_url="https://api.example.test/v1",
            default_model="gpt-4o-mini",
            max_retries=0,
            http_client=http_client,
        )
        res_bad = await provider_bad.generate(
            LLMGenerationRequest(
                messages=[LLMMessage(role="user", content="Hi")],
                json_mode=True,
            )
        )
        assert res_bad.structured_data is None
        assert res_bad.invalid_structured_output is True
        assert res_bad.retry_count == 0
        assert res_bad.latency_ms >= 0.0

    # 3. Exhausted timeout and 429 scrub secret API key cleanly
    def handler_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(f"Read timeout using Bearer {secret_key}")

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler_timeout)
    ) as http_client:
        provider_to = OpenAICompatibleLLMProvider(
            api_key=secret_key,
            base_url="https://api.example.test/v1",
            default_model="gpt-4o-mini",
            max_retries=1,
            retry_delay_seconds=0.0,
            http_client=http_client,
        )
        with pytest.raises(AITimeoutError) as exc_info:
            await provider_to.generate(
                LLMGenerationRequest(messages=[LLMMessage(role="user", content="Hi")])
            )
        assert secret_key not in str(exc_info.value)

    def handler_429(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            headers={"Retry-After": "1"},
            json={"error": f"Quota exceeded for Bearer {secret_key}"},
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler_429)
    ) as http_client:
        provider_rl = OpenAICompatibleLLMProvider(
            api_key=secret_key,
            base_url="https://api.example.test/v1",
            default_model="gpt-4o-mini",
            max_retries=1,
            retry_delay_seconds=0.0,
            http_client=http_client,
        )
        with pytest.raises(AIRateLimitError) as exc_rl:
            await provider_rl.generate(
                LLMGenerationRequest(messages=[LLMMessage(role="user", content="Hi")])
            )
        assert secret_key not in str(exc_rl.value)

    assert secret_key not in redact_secrets(
        f"Authorization: Bearer {secret_key}", extra_secrets=[secret_key]
    )


@pytest.mark.asyncio
async def test_reliability_conversation_handles_invalid_json_and_api_errors_gracefully(
    client: AsyncClient,
):
    """Conversation turn persists metadata telemetry and recovers on provider errors/malformed JSON."""
    env = await seed_sunrise_developers_qa_env(client, email_suffix="_rel")
    lead = await create_fictional_lead(
        client,
        env.owner_headers,
        index=60,
        full_name="Reliability Lead [FICTIONAL TEST DATA]",
        project_id=env.project_residency["id"],
    )
    conv_resp = await client.post(
        "/api/v1/conversations",
        json={
            "lead_id": lead["id"],
            "agent_config_id": env.agent_residency["id"],
            "project_id": env.project_residency["id"],
        },
        headers=env.owner_headers,
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]

    # Turn 1 returns malformed JSON -> graceful handling + invalid_structured_output tracked
    class MalformedAndTimeoutProvider(InstrumentedQAProvider):
        def __init__(self) -> None:
            super().__init__([])
            self._step = 0

        async def generate(self, request: LLMGenerationRequest):
            self._step += 1
            if self._step == 1:
                from app.integrations.llm.base import LLMGenerationResult

                return LLMGenerationResult(
                    raw_text="Definitely not JSON; Sunrise Residency starts at INR 45 Lakhs.",
                    structured_data=None,
                    provider="mock_reliability",
                    model="mock-rel-1",
                    prompt_tokens=150,
                    completion_tokens=45,
                    latency_ms=12.5,
                    retry_count=0,
                    invalid_structured_output=True,
                )
            raise AITimeoutError(
                "Timed out with api_key=sk-secret99999",
                provider="mock_reliability",
                extra_secrets=["sk-secret99999"],
            )

    provider = MalformedAndTimeoutProvider()
    app.dependency_overrides[get_llm_provider] = lambda: provider
    try:
        t1 = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"content": "Hi, tell me about 2BHK pricing."},
            headers=env.owner_headers,
        )
        assert t1.status_code == 200, t1.text
        m1 = t1.json()["assistant_message"]
        meta1 = m1["metadata_json"] or {}
        assert meta1.get("provider") == "mock_reliability"
        assert meta1.get("model") == "mock-rel-1"
        assert meta1.get("latency_ms") == 12.5
        assert meta1.get("invalid_structured_output") is True

        # Turn 2 experiences AITimeoutError -> conversation falls back gracefully without exposing secrets
        t2 = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"content": "Are you still there?"},
            headers=env.owner_headers,
        )
        assert t2.status_code == 200, t2.text
        d2 = t2.json()
        assert d2["fallback_used"] is True
        assert "sk-secret" not in (d2["conversation"]["last_error"] or "")
        assert "sk-secret" not in d2["assistant_message"]["content"]
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_LLM_QA") != "1" or not has_valid_live_llm_api_key(),
    reason="Live LLM integration test disabled by default (set RUN_LIVE_LLM_QA=1 and a valid LLM_API_KEY).",
)
@pytest.mark.asyncio
async def test_optional_live_llm_provider_smoke(client: AsyncClient):
    """Optional opt-in live LLM smoke verification against configured external provider."""
    env = await seed_sunrise_developers_qa_env(client, email_suffix="_live")
    lead = await create_fictional_lead(
        client,
        env.owner_headers,
        index=70,
        full_name="Live QA Lead [FICTIONAL TEST DATA]",
        project_id=env.project_residency["id"],
    )
    conv_resp = await client.post(
        "/api/v1/conversations",
        json={
            "lead_id": lead["id"],
            "agent_config_id": env.agent_residency["id"],
            "project_id": env.project_residency["id"],
        },
        headers=env.owner_headers,
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]

    live = build_llm_provider()
    app.dependency_overrides[get_llm_provider] = lambda: live
    try:
        turn = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={
                "content": (
                    "Yes, Live QA Lead speaking and now is fine. "
                    "What configurations and starting price does Sunrise Residency have?"
                )
            },
            headers=env.owner_headers,
        )
        assert turn.status_code == 200, turn.text
        data = turn.json()
        meta = data["assistant_message"]["metadata_json"] or {}
        assert meta.get("provider")
        assert meta.get("model")
        assert meta.get("latency_ms", 0) > 0
        assert settings.LLM_API_KEY not in data["assistant_message"]["content"]
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)
