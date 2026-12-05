"""OpenAI-compatible adapter (Groq, OpenRouter): offline via httpx.MockTransport."""
import json

import httpx
import pytest
from pydantic import BaseModel

from content_machine.router.base import ModelError, ProviderError, ProviderRejected
from content_machine.router.openai_compatible import OpenAICompatibleAdapter


class Score(BaseModel):
    score: int
    reason: str


def adapter(handler, **kw):
    return OpenAICompatibleAdapter("https://api.example.test/v1", "sk-test", name="example",
                                   transport=httpx.MockTransport(handler), **kw)


def reply(content, status=200):
    return lambda request: httpx.Response(status, json={"choices": [{"message": {"content": content}}]})


def test_sends_bearer_messages_and_returns_text():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["title"] = request.headers.get("x-title")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "hello"}}]})

    out = adapter(handler, extra_headers={"X-Title": "Content Machine"}).complete(
        "model-a", "hi", system="be brief", max_tokens=50, temperature=0.2)
    assert out == "hello"
    assert seen["url"] == "https://api.example.test/v1/chat/completions"
    assert seen["auth"] == "Bearer sk-test"
    assert seen["title"] == "Content Machine"
    assert seen["body"]["model"] == "model-a"
    assert seen["body"]["messages"] == [{"role": "system", "content": "be brief"},
                                        {"role": "user", "content": "hi"}]
    assert seen["body"]["max_tokens"] == 50 and seen["body"]["temperature"] == 0.2


@pytest.mark.parametrize("content", [
    '{"score": 7, "reason": "ok"}',
    'Sure:\n```json\n{"score": 7, "reason": "ok"}\n```',
    '<think>hmm {"score": 1}</think>Here it is {"score": 7, "reason": "ok"} done',
])
def test_schema_output_is_validated_and_extracted(content):
    result = adapter(reply(content)).complete("m", "rate it", schema=Score)
    assert result == Score(score=7, reason="ok")


def test_schema_instruction_appended_to_prompt():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"score":1,"reason":"x"}'}}]})

    adapter(handler).complete("m", "rate it", schema=Score)
    assert "JSON schema" in seen["body"]["messages"][-1]["content"]
    assert "response_format" not in seen["body"]


def test_strips_reasoning_blocks_from_text():
    assert adapter(reply("<think>secret plan</think>\nFinal answer")).complete("m", "q") == "Final answer"


@pytest.mark.parametrize("status", [401, 403, 408, 429, 500, 503])
def test_quota_auth_and_server_errors_are_provider_rejections(status):
    with pytest.raises(ProviderRejected):
        adapter(reply("x", status)).complete("m", "q")


def test_other_4xx_is_model_error():
    with pytest.raises(ModelError):
        adapter(reply("x", 400)).complete("m", "q")


@pytest.mark.parametrize("content", ["", "<think>only thinking</think>", None])
def test_empty_output_is_model_error(content):
    with pytest.raises(ModelError):
        adapter(reply(content)).complete("m", "q")


def test_schema_invalid_output_is_model_error():
    with pytest.raises(ModelError):
        adapter(reply('{"score": "high"}')).complete("m", "q", schema=Score)


def test_network_error_is_provider_error_without_key_leak():
    def handler(request):
        raise httpx.ConnectError("boom")

    with pytest.raises(ProviderError) as raised:
        adapter(handler).complete("m", "q")
    assert "sk-test" not in str(raised.value)


def test_rejects_insecure_or_blank_configuration():
    with pytest.raises(ValueError):
        OpenAICompatibleAdapter("http://plain.example/v1", "k")
    with pytest.raises(ValueError):
        OpenAICompatibleAdapter("https://api.example.test/v1", "  ")


def test_timeout_override_must_be_positive():
    with pytest.raises(ValueError):
        adapter(reply("x")).complete("m", "q", timeout_s=0)


def _rate_limited_then(content, retry_after="2", times=1):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] <= times:
            return httpx.Response(429, headers={"retry-after": retry_after}, json={})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})
    return handler, calls


def test_short_retry_after_is_waited_out():
    handler, calls = _rate_limited_then("ok")
    a = adapter(handler)
    slept = []
    a._sleep = slept.append
    assert a.complete("m", "q") == "ok"
    assert calls["n"] == 2 and slept == [2.0]


@pytest.mark.parametrize("retry_after", ["60", "Wed, 21 Oct 2026 07:28:00 GMT", None])
def test_long_or_unknown_retry_after_fails_over_immediately(retry_after):
    handler, calls = _rate_limited_then("ok", retry_after=retry_after or "")
    a = adapter(handler)
    a._sleep = lambda s: pytest.fail("should not sleep")
    with pytest.raises(ProviderRejected):
        a.complete("m", "q")
    assert calls["n"] == 1


def test_rate_limit_retries_are_bounded():
    handler, calls = _rate_limited_then("ok", times=5)
    a = adapter(handler)
    a._sleep = lambda s: None
    with pytest.raises(ProviderRejected):
        a.complete("m", "q")
    assert calls["n"] == 3


def test_wait_never_exceeds_the_call_timeout():
    handler, calls = _rate_limited_then("ok", retry_after="5")
    a = adapter(handler, timeout_s=3)
    a._sleep = lambda s: pytest.fail("should not sleep past the deadline")
    with pytest.raises(ProviderRejected):
        a.complete("m", "q")
