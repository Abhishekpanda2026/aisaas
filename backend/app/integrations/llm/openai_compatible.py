"""
OpenAI-compatible REST LLM adapter using httpx.
Works with OpenAI, Google Gemini OpenAI-compatible endpoint, Groq, and other
OpenAI Chat Completions compatible endpoints.
"""

import asyncio
import logging
import time
from typing import Any

import httpx

from app.integrations.llm.base import (
    BaseLLMProvider,
    LLMGenerationRequest,
    LLMGenerationResult,
    extract_json_object,
)
from app.integrations.llm.exceptions import (
    AIConfigurationError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
    redact_secrets,
)

logger = logging.getLogger("app.integrations.llm")


class OpenAICompatibleLLMProvider(BaseLLMProvider):
    """Async httpx client for OpenAI-compatible `/chat/completions` APIs."""

    def __init__(
        self,
        *,
        provider_name: str = "openai_compatible",
        api_key: str,
        base_url: str,
        default_model: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        retry_delay_seconds: float = 0.5,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._provider_name = provider_name
        self._api_key = (api_key or "").strip()
        self._base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self._default_model = default_model or "gpt-4o-mini"
        self._timeout_seconds = timeout_seconds
        self._max_retries = max(0, max_retries)
        self._retry_delay_seconds = max(0.0, retry_delay_seconds)
        self._http_client = http_client

    @property
    def provider_name(self) -> str:
        return self._provider_name

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def default_model(self) -> str:
        return self._default_model

    async def generate(
        self, request: LLMGenerationRequest
    ) -> LLMGenerationResult:
        if not self._api_key:
            raise AIConfigurationError(
                "LLM_API_KEY is not configured.",
                provider=self._provider_name,
            )

        model = request.model or self._default_model
        url = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model,
            "messages": [m.model_dump() for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if request.json_mode:
            payload["response_format"] = {"type": "json_object"}

        secrets = [self._api_key]
        last_error: AIProviderError | None = None
        started = time.perf_counter()

        for attempt in range(self._max_retries + 1):
            try:
                response = await self._send_request(url, headers, payload)
            except httpx.TimeoutException as exc:
                safe_msg = redact_secrets(
                    f"AI provider request timed out: {exc}",
                    extra_secrets=secrets,
                )
                logger.warning(
                    "LLM timeout (provider=%s, attempt=%s/%s): %s",
                    self._provider_name,
                    attempt + 1,
                    self._max_retries + 1,
                    safe_msg,
                )
                last_error = AITimeoutError(
                    safe_msg,
                    provider=self._provider_name,
                    extra_secrets=secrets,
                )
                if attempt < self._max_retries:
                    await self._backoff(attempt)
                    continue
                raise last_error
            except httpx.HTTPError as exc:
                safe_msg = redact_secrets(
                    f"AI provider transport error: {exc}",
                    extra_secrets=secrets,
                )
                logger.warning(
                    "LLM transport error (provider=%s, attempt=%s/%s): %s",
                    self._provider_name,
                    attempt + 1,
                    self._max_retries + 1,
                    safe_msg,
                )
                last_error = AIProviderError(
                    safe_msg,
                    provider=self._provider_name,
                    code="ai_transport_error",
                    retryable=True,
                    extra_secrets=secrets,
                )
                if attempt < self._max_retries:
                    await self._backoff(attempt)
                    continue
                raise last_error

            if response.status_code == 200:
                latency_ms = round(
                    max(0.01, (time.perf_counter() - started) * 1000.0), 2
                )
                return self._parse_success_response(
                    response,
                    model,
                    secrets,
                    request_json_mode=request.json_mode,
                    latency_ms=latency_ms,
                    retry_count=attempt,
                )

            body_snippet = redact_secrets(
                response.text[:300],
                extra_secrets=secrets,
            )

            if response.status_code == 429:
                retry_after = self._parse_retry_after(response)
                logger.warning(
                    "LLM rate limited (provider=%s, attempt=%s/%s, status=429)",
                    self._provider_name,
                    attempt + 1,
                    self._max_retries + 1,
                )
                last_error = AIRateLimitError(
                    f"AI provider rate limited request: {body_snippet}",
                    provider=self._provider_name,
                    retry_after=retry_after,
                    extra_secrets=secrets,
                )
                if attempt < self._max_retries:
                    await self._backoff(attempt, retry_after=retry_after)
                    continue
                raise last_error

            if response.status_code in (500, 502, 503, 504):
                logger.warning(
                    "LLM upstream error (provider=%s, status=%s, attempt=%s/%s): %s",
                    self._provider_name,
                    response.status_code,
                    attempt + 1,
                    self._max_retries + 1,
                    body_snippet,
                )
                last_error = AIProviderError(
                    f"AI provider returned HTTP {response.status_code}: {body_snippet}",
                    provider=self._provider_name,
                    code="ai_upstream_error",
                    retryable=True,
                    extra_secrets=secrets,
                )
                if attempt < self._max_retries:
                    await self._backoff(attempt)
                    continue
                raise last_error

            if response.status_code in (401, 403):
                logger.error(
                    "LLM authentication failed (provider=%s, status=%s)",
                    self._provider_name,
                    response.status_code,
                )
                raise AIConfigurationError(
                    f"AI provider rejected credentials (HTTP {response.status_code}).",
                    provider=self._provider_name,
                    extra_secrets=secrets,
                )

            logger.error(
                "LLM error (provider=%s, status=%s): %s",
                self._provider_name,
                response.status_code,
                body_snippet,
            )
            raise AIProviderError(
                f"AI provider returned HTTP {response.status_code}: {body_snippet}",
                provider=self._provider_name,
                code="ai_http_error",
                retryable=False,
                extra_secrets=secrets,
            )

        raise last_error or AIProviderError(
            "AI provider failed after retries.",
            provider=self._provider_name,
        )

    async def _send_request(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
    ) -> httpx.Response:
        if self._http_client is not None:
            return await self._http_client.post(
                url,
                headers=headers,
                json=payload,
                timeout=self._timeout_seconds,
            )

        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            return await client.post(url, headers=headers, json=payload)

    async def _backoff(
        self,
        attempt: int,
        *,
        retry_after: float | None = None,
    ) -> None:
        if self._retry_delay_seconds <= 0:
            return
        delay = self._retry_delay_seconds * (attempt + 1)
        if retry_after is not None:
            delay = min(max(retry_after, self._retry_delay_seconds), 5.0)
        await asyncio.sleep(delay)

    @staticmethod
    def _parse_retry_after(response: httpx.Response) -> float | None:
        raw = response.headers.get("Retry-After")
        if not raw:
            return None
        try:
            return float(raw)
        except ValueError:
            return None

    def _parse_success_response(
        self,
        response: httpx.Response,
        requested_model: str,
        secrets: list[str],
        *,
        request_json_mode: bool = True,
        latency_ms: float = 0.0,
        retry_count: int = 0,
    ) -> LLMGenerationResult:
        try:
            data = response.json()
        except ValueError as exc:
            raise AIProviderError(
                f"AI provider returned invalid JSON payload: {exc}",
                provider=self._provider_name,
                code="ai_invalid_response",
                extra_secrets=secrets,
            )

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise AIProviderError(
                "AI provider response did not include any choices.",
                provider=self._provider_name,
                code="ai_empty_response",
                extra_secrets=secrets,
            )

        message_obj = choices[0].get("message") if isinstance(choices[0], dict) else None
        raw_content = message_obj.get("content") if isinstance(message_obj, dict) else None

        if isinstance(raw_content, list):
            parts = [
                part.get("text", "")
                for part in raw_content
                if isinstance(part, dict)
            ]
            raw_text = "".join(parts).strip()
        elif isinstance(raw_content, str):
            raw_text = raw_content.strip()
        else:
            raw_text = ""

        if not raw_text:
            raise AIProviderError(
                "AI provider returned an empty message content.",
                provider=self._provider_name,
                code="ai_empty_response",
                extra_secrets=secrets,
            )

        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        structured = extract_json_object(raw_text)
        invalid_structured = bool(request_json_mode and structured is None)

        return LLMGenerationResult(
            raw_text=raw_text,
            structured_data=structured,
            provider=self._provider_name,
            model=str(data.get("model") or requested_model),
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            latency_ms=latency_ms,
            retry_count=retry_count,
            invalid_structured_output=invalid_structured,
        )
