"""CONTENT_MACHINE_AI: free providers first, relay kept as a paid fallback."""
import pytest

from content_machine import bootstrap
from content_machine.config import load_config
from content_machine.router.base import ModelError, ProviderRejected


class Scripted:
    def __init__(self, outcome):
        self.outcome, self.calls = outcome, []

    def complete(self, model, prompt, **kw):
        self.calls.append(model)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def test_auto_without_free_credentials_keeps_relay_config():
    cfg = load_config()
    assert cfg.ai_mode == "relay"
    assert cfg.models.writer == "qwen3.8-max"


def test_auto_with_free_credentials_switches_models_to_aliases(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    cfg = load_config()
    assert cfg.ai_mode == "free"
    assert cfg.models.writer == "free-strong" and cfg.models.scanner == "free-fast"
    assert set(cfg.models.council.values()) <= {"free-strong", "free-fast"}
    assert cfg.relay_model_map == {"free-strong": "qwen3.8-max", "free-fast": "qwen3.8-flash"}
    assert "ai_mode" not in cfg.model_dump()


def test_relay_mode_never_switches(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    monkeypatch.setenv("CONTENT_MACHINE_AI", "relay")
    assert load_config().models.writer == "qwen3.8-max"


def test_demo_mode_wins_over_free_mode(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    cfg = load_config()
    assert cfg.ai_mode == "relay" and cfg.models.writer.startswith("gemini-")


def test_free_router_orders_free_first_and_relay_last(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://relay.example.test/apps/anthropic")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "relay-token")
    router = bootstrap.make_router(load_config())
    assert list(router.routes) == ["groq", "token_plan_relay"]
    assert router.fallthrough_model_errors is True


def test_unconfigured_relay_is_not_a_fallback_route(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert list(bootstrap.make_router(load_config()).routes) == ["groq"]


@pytest.mark.parametrize("failure", [ProviderRejected("429"), ModelError("bad json")])
def test_falls_back_to_relay_with_its_own_model_names(monkeypatch, failure):
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://relay.example.test/apps/anthropic")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "relay-token")
    cfg = load_config()
    router = bootstrap.make_router(cfg)
    groq, relay = Scripted(failure), Scripted("from-relay")
    router.routes["groq"].adapter.adapter = groq
    router.routes["token_plan_relay"].adapter.adapter = relay
    assert router.complete([cfg.models.writer], "hi") == "from-relay"
    assert groq.calls == ["llama-3.3-70b-versatile"]
    assert relay.calls == ["qwen3.8-max"]
