"""Provider-independent live LLM adapter (Groq primary, strictly gated by ENABLE_LIVE_EVAL)."""

import json
import time
from typing import Any

import httpx

from app.adapters.base import AdapterContext, NormalizedResult, TargetAdapter
from app.core.config import Settings
from app.core.errors import BadRequestError

GROQ_CHAT_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqTargetAdapter(TargetAdapter):
    """OpenAI-compatible Groq chat completions adapter with single-dispatch safety.

    Never auto-retries uncertain timeouts or non-idempotent requests.
    Missing usage metadata stays None (never fabricated as 0).
    """

    def __init__(
        self,
        settings: Settings,
        *,
        model_id: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 512,
        system_prompt: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not settings.ENABLE_LIVE_EVAL:
            raise BadRequestError(
                "Live model evaluation is disabled by default (ENABLE_LIVE_EVAL=false).",
                code="live_eval_disabled",
            )
        if not settings.GROQ_API_KEY:
            raise BadRequestError(
                "GROQ_API_KEY is not configured in ignored .env.",
                code="provider_credentials_missing",
            )
        resolved_model = (model_id or settings.GROQ_MODEL).strip()
        if not resolved_model:
            raise BadRequestError(
                "No Groq model identifier specified or configured.",
                code="provider_model_missing",
            )
        self._api_key = settings.GROQ_API_KEY
        self.model_id = resolved_model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.system_prompt = system_prompt
        self.timeout_seconds = settings.REQUEST_TIMEOUT_SECONDS
        self._transport = transport

    def run(self, context: AdapterContext, case_input: dict[str, Any]) -> NormalizedResult:
        _ = context
        start = time.perf_counter()
        messages: list[dict[str, str]] = []
        if self.system_prompt:
            messages.append({"role": "system", "content": self.system_prompt})
        prompt = str(case_input.get("question") or case_input.get("prompt") or "")
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self.model_id,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        try:
            with httpx.Client(
                timeout=self.timeout_seconds,
                follow_redirects=False,
                transport=self._transport,
            ) as client:
                resp = client.post(GROQ_CHAT_COMPLETIONS_URL, json=payload, headers=headers)
            elapsed_ms = max(0, int((time.perf_counter() - start) * 1000))

            if resp.status_code in {401, 403}:
                return NormalizedResult(
                    target_status="error",
                    error_code="provider_auth_failed",
                    elapsed_ms=elapsed_ms,
                    model_id=self.model_id,
                )
            if resp.status_code == 404:
                return NormalizedResult(
                    target_status="error",
                    error_code="unsupported_model",
                    elapsed_ms=elapsed_ms,
                    model_id=self.model_id,
                )
            if resp.status_code == 429:
                return NormalizedResult(
                    target_status="error",
                    error_code="provider_rate_limited",
                    elapsed_ms=elapsed_ms,
                    model_id=self.model_id,
                )
            if resp.status_code >= 400:
                return NormalizedResult(
                    target_status="error",
                    error_code=f"provider_http_{resp.status_code}",
                    elapsed_ms=elapsed_ms,
                    model_id=self.model_id,
                )

            data = resp.json()
            if not isinstance(data, dict) or not data.get("choices"):
                return NormalizedResult(
                    target_status="malformed",
                    error_code="invalid_provider_response",
                    elapsed_ms=elapsed_ms,
                    model_id=self.model_id,
                )

            choice = data["choices"][0]
            msg = choice.get("message") or {}
            content = msg.get("content")
            raw_usage = data.get("usage")
            usage_norm: dict[str, Any] | None = None
            if isinstance(raw_usage, dict):
                usage_norm = {
                    "input_tokens": raw_usage.get("prompt_tokens"),
                    "output_tokens": raw_usage.get("completion_tokens"),
                    "total_tokens": raw_usage.get("total_tokens"),
                }

            return NormalizedResult(
                output={"answer": content, "finish_reason": choice.get("finish_reason")},
                raw_output=content if isinstance(content, str) else None,
                target_status="ok",
                elapsed_ms=elapsed_ms,
                usage=usage_norm,
                model_id=data.get("model") or self.model_id,
                evidence_metadata={
                    "provider": "groq",
                    "requested_model_id": self.model_id,
                    "returned_model_id": data.get("model"),
                    "provider_request_id": data.get("id"),
                    "temperature": self.temperature,
                    "max_tokens": self.max_tokens,
                },
            )
        except httpx.TimeoutException:
            return NormalizedResult(
                target_status="timeout",
                error_code="provider_timeout",
                elapsed_ms=max(0, int((time.perf_counter() - start) * 1000)),
                model_id=self.model_id,
            )
        except (httpx.ConnectError, httpx.HTTPError):
            return NormalizedResult(
                target_status="error",
                error_code="provider_unavailable",
                elapsed_ms=max(0, int((time.perf_counter() - start) * 1000)),
                model_id=self.model_id,
            )
        except (json.JSONDecodeError, ValueError):
            return NormalizedResult(
                target_status="malformed",
                error_code="invalid_provider_response",
                elapsed_ms=max(0, int((time.perf_counter() - start) * 1000)),
                model_id=self.model_id,
            )
