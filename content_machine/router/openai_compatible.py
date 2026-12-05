"""Adapter for OpenAI-compatible Chat Completions APIs (Groq, OpenRouter, ...).

Many free LLM tiers expose the same ``POST {base_url}/chat/completions`` shape.
One adapter covers all of them; each provider only supplies its base URL, key
and model ids. Structured output is requested by prompt and validated locally
with Pydantic, because ``response_format`` support differs between providers
and free models.
"""
from __future__ import annotations

import json
import math
import re
import time
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from .base import ModelError, ProviderError, ProviderRejected

MAX_RESPONSE_BYTES = 1_000_000
# Free tiers rate-limit per minute. A short Retry-After is cheaper to wait out
# than failing over; a long one means move on to the next provider.
MAX_RETRY_AFTER_S = 10.0
MAX_RATE_LIMIT_RETRIES = 2


def _retry_after_s(resp) -> float | None:
    raw = resp.headers.get("retry-after")
    try:
        value = float(raw) if raw is not None else None
    except ValueError:
        return None  # HTTP-date form: treat as long
    return value if value is not None and math.isfinite(value) and value >= 0 else None
_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)
_FENCE = re.compile(r"```(?:json)?\s*(\{.*\})\s*```", re.S)
_OBJECT = re.compile(r"\{.*\}", re.S)


def _extract_json(text: str, schema: type[BaseModel]) -> BaseModel:
    """Validate the reply, tolerating code fences or prose around one object."""
    candidates = [text.strip()]
    fenced = _FENCE.search(text)
    if fenced:
        candidates.append(fenced.group(1))
    bare = _OBJECT.search(text)
    if bare:
        candidates.append(bare.group(0))
    for candidate in candidates:
        try:
            return schema.model_validate_json(candidate)
        except (ValidationError, ValueError):
            continue
    raise ValueError("no schema-valid JSON object in response")


class OpenAICompatibleAdapter:
    """ModelRouter route adapter for any OpenAI-compatible endpoint.

    complete(model, prompt, *, system=None, schema=None, **kw) -> str | BaseModel
    Raises ProviderRejected for auth/quota/server errors (try the next route),
    ProviderError for network failures, ModelError for unusable output.
    """

    protocol = "openai_compatible"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        name: str = "openai_compatible",
        timeout_s: float = 30.0,
        extra_headers: dict[str, str] | None = None,
        transport: Any = None,
    ):
        if not isinstance(base_url, str) or not base_url.startswith("https://"):
            raise ValueError("An https base URL is required")
        if not isinstance(api_key, str) or not api_key.strip() or any(c.isspace() for c in api_key.strip()):
            raise ValueError(f"A valid API key is required for {name}")
        if not isinstance(timeout_s, (int, float)) or not math.isfinite(timeout_s) or not 0 < timeout_s <= 300:
            raise ValueError("timeout_s must be between 0 and 300 seconds")
        self.name = name
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._key = api_key.strip()
        self._timeout_s = float(timeout_s)
        self._headers = dict(extra_headers or {})
        self._transport = transport  # test seam only
        self._sleep = time.sleep  # test seam only

    def complete(
        self,
        model: str,
        prompt: str,
        *,
        system: str | None = None,
        schema: type[BaseModel] | None = None,
        **kw: Any,
    ):
        timeout_s = self._timeout_s
        requested = kw.pop("timeout_s", None)
        if requested is not None:
            if (isinstance(requested, bool) or not isinstance(requested, (int, float))
                    or not math.isfinite(requested) or requested <= 0):
                raise ValueError("timeout_s must be a positive number")
            timeout_s = min(timeout_s, float(requested))
        if schema is not None:
            prompt += (
                "\n\nReturn ONLY a single valid JSON object matching this JSON schema "
                "(no code fences, no commentary):\n" + json.dumps(schema.model_json_schema())
            )
        messages = [{"role": "system", "content": system}] if system else []
        messages.append({"role": "user", "content": prompt})
        payload: dict[str, Any] = {"model": model, "messages": messages, "stream": False}
        max_tokens = kw.get("max_tokens")
        if isinstance(max_tokens, int) and not isinstance(max_tokens, bool) and max_tokens > 0:
            payload["max_tokens"] = max_tokens
        if kw.get("temperature") is not None:
            payload["temperature"] = kw["temperature"]
        headers = {"Authorization": f"Bearer {self._key}", "Accept": "application/json", **self._headers}
        deadline = time.monotonic() + timeout_s
        retries = 0
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProviderError(f"{self.name} request timed out")
            try:
                with httpx.Client(transport=self._transport, trust_env=False,
                                  follow_redirects=False, timeout=remaining) as client:
                    resp = client.post(self._url, json=payload, headers=headers)
            except httpx.HTTPError:
                raise ProviderError(f"{self.name} network error") from None
            wait = _retry_after_s(resp) if resp.status_code == 429 else None
            if (wait is not None and wait <= MAX_RETRY_AFTER_S and retries < MAX_RATE_LIMIT_RETRIES
                    and time.monotonic() + wait < deadline - 1.0):
                retries += 1
                self._sleep(wait)
                continue
            break
        status = resp.status_code
        if status in (401, 403, 408, 429) or status >= 500:
            raise ProviderRejected(f"{self.name} request unavailable (HTTP {status})")
        if status != 200:
            raise ModelError(f"{self.name} rejected the request (HTTP {status})")
        if len(resp.content) > MAX_RESPONSE_BYTES:
            raise ModelError(f"{self.name} response exceeds the size limit")
        try:
            data = resp.json()
            if not isinstance(data, dict) or data.get("error"):
                raise ValueError("provider error")
            message = data["choices"][0]["message"]
            text = message.get("content")
            if message.get("refusal"):
                raise ValueError("refused")
            if not isinstance(text, str):
                raise ValueError("missing content")
            text = _THINK.sub("", text).strip()
            if not text:
                raise ValueError("empty content")
            return _extract_json(text, schema) if schema is not None else text
        except (KeyError, IndexError, TypeError, ValueError):
            raise ModelError(f"{self.name} returned an invalid, empty, or refused response") from None
