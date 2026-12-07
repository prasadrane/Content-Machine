"""Routing failures become one actionable, key-free sentence."""
from content_machine.router.base import AllRoutesFailed
from content_machine.router.diagnose import explain, find_routing_failure


def failed(*attempts):
    return AllRoutesFailed(list(attempts))


def test_rejected_keys_name_the_env_vars_to_fix():
    code, detail = explain(failed(("free-strong", "groq", "provider-level: groq request unavailable (HTTP 401)"),
                                  ("free-strong", "gemini", "provider-level: gemini request unavailable (HTTP 403)")))
    assert code == "ai_key_rejected"
    assert "groq, gemini" in detail and "GROQ_API_KEY" in detail and "GEMINI_API_KEY" in detail
    assert "doctor" in detail


def test_relay_key_rejection_names_relay_token():
    code, detail = explain(failed(("qwen", "token_plan_relay",
                                   "provider-level: AuthenticationError: Error code: 401 - secret body")))
    assert code == "ai_key_rejected" and "ANTHROPIC_AUTH_TOKEN" in detail
    assert "secret body" not in detail


def test_rate_limits_network_and_mixed_failures():
    assert explain(failed(("m", "groq", "groq request unavailable (HTTP 429)")))[0] == "ai_rate_limited"
    assert explain(failed(("m", "groq", "provider-level: groq network error")))[0] == "ai_unreachable"
    code, detail = explain(failed(("m", "groq", "groq request unavailable (HTTP 429)"),
                                  ("m", "openrouter", "model-level: openrouter returned an invalid response")))
    assert code == "ai_all_failed"
    assert "groq: HTTP 429" in detail and "openrouter: unusable answer" in detail


def test_nothing_configured():
    assert explain(failed(("m", "token_plan_relay", "route not configured")))[0] == "ai_not_configured"
    assert explain(failed())[0] == "ai_not_configured"


def test_finds_wrapped_routing_failure():
    inner = failed(("m", "groq", "HTTP 401"))
    try:
        try:
            raise inner
        except AllRoutesFailed as error:
            raise RuntimeError("step failed") from error
    except RuntimeError as outer:
        assert find_routing_failure(outer) is inner
    assert find_routing_failure(ValueError("x")) is None
