"""CONTENT_MACHINE_AI: free providers first, relay kept as a paid fallback."""
import os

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


def _fake_dotenv(monkeypatch, tmp_path):
    """Point config.load_local_env at a throwaway .env holding a free key and a relay token."""
    import dotenv

    env_file = tmp_path / ".env"
    env_file.write_text("GROQ_API_KEY=gsk-from-dotenv\nANTHROPIC_AUTH_TOKEN=relay-from-dotenv\n")
    real_load = dotenv.load_dotenv
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: real_load(env_file))
    for name in ("GROQ_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(name, raising=False)  # teardown removes whatever the load adds
    # The relay base URL is often already in a developer's shell; with the token it goes live.
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://relay.example.test/apps/anthropic")


def test_dotenv_with_ai_keys_does_not_change_routing_in_tests(monkeypatch, tmp_path):
    from content_machine import config, diagnostics

    _fake_dotenv(monkeypatch, tmp_path)
    assert config.load_local_env() is False
    assert "GROQ_API_KEY" not in os.environ and "ANTHROPIC_AUTH_TOKEN" not in os.environ
    status = diagnostics.ai_status()
    assert status["active"] == "relay" and status["ready"] is False


def test_dotenv_still_loads_outside_the_test_suite(monkeypatch, tmp_path):
    from content_machine import config, diagnostics

    _fake_dotenv(monkeypatch, tmp_path)
    monkeypatch.delenv(config.SKIP_DOTENV_ENV)  # raises if conftest stopped setting it
    assert config.load_local_env() is True
    assert os.environ["GROQ_API_KEY"] == "gsk-from-dotenv"
    assert diagnostics.ai_status()["ready"] is True


def test_ambient_relay_credentials_never_reach_a_test():
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY"):
        assert name not in os.environ, f"{name} would let a test call the real relay"


def test_doctor_reports_missing_provider_and_exits_nonzero(capsys):
    from content_machine.__main__ import _cmd_doctor

    assert _cmd_doctor(None) == 1
    out = capsys.readouterr().out
    assert "[!!] AI provider" in out and "GROQ_API_KEY" in out


def test_doctor_shows_free_chain_without_secret_values(monkeypatch, capsys):
    from content_machine import diagnostics

    monkeypatch.setenv("GROQ_API_KEY", "gsk-very-secret")
    monkeypatch.setattr(diagnostics, "UI_INDEX", diagnostics.REPO_ROOT / "README.md")
    status = diagnostics.ai_status()
    assert status["active"] == "free" and status["ready"] and status["free_providers"] == ["groq"]
    rows = dict((label, (ok, detail)) for label, ok, detail in diagnostics.checks())
    assert rows["AI provider"][0] is True
    assert "groq" in rows["AI provider"][1]
    assert "gsk-very-secret" not in repr(rows)


def test_meta_reports_ai_readiness_locally(monkeypatch):
    from fastapi.testclient import TestClient
    from content_machine.api.app import app

    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    monkeypatch.delenv("CONTENT_MACHINE_DEPLOYMENT_MODE", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    body = TestClient(app).get("/api/meta").json()
    assert body["llm"] == "free" and body["ai_ready"] is True and body["ai_providers"] == ["groq"]


def test_local_defaults_make_workflow_tab_work(monkeypatch):
    from content_machine import diagnostics

    for name in ("CONTENT_MACHINE_WORKFLOW_MODE", "CONTENT_MACHINE_LOCAL_OWNER_ID",
                 "CONTENT_MACHINE_WORKFLOW_AI", "CONTENT_MACHINE_DEPLOYMENT_MODE", "VERCEL"):
        monkeypatch.delenv(name, raising=False)
    assert diagnostics.local_defaults() == {
        "CONTENT_MACHINE_WORKFLOW_MODE": "trusted_local",
        "CONTENT_MACHINE_LOCAL_OWNER_ID": "local-owner",
    }
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    assert diagnostics.local_defaults()["CONTENT_MACHINE_WORKFLOW_AI"] == "1"
    monkeypatch.setenv("CONTENT_MACHINE_WORKFLOW_AI", "0")
    assert "CONTENT_MACHINE_WORKFLOW_AI" not in diagnostics.local_defaults()

    monkeypatch.setenv("CONTENT_MACHINE_DEPLOYMENT_MODE", "hosted")
    assert diagnostics.local_defaults() == {}


def test_workflow_api_answers_locally_after_defaults(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from content_machine import diagnostics
    from content_machine.api.app import app

    for name in ("CONTENT_MACHINE_WORKFLOW_MODE", "CONTENT_MACHINE_LOCAL_OWNER_ID",
                 "CONTENT_MACHINE_DEPLOYMENT_MODE", "VERCEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CONTENT_MACHINE_HOME", str(tmp_path))
    for key, value in diagnostics.local_defaults().items():
        monkeypatch.setenv(key, value)
    client = TestClient(app, client=("127.0.0.1", 5000))
    assert client.get("/api/workflow/items").status_code == 200


def test_check_keys_reports_each_provider_without_secrets(monkeypatch):
    import httpx
    from content_machine import diagnostics

    monkeypatch.setenv("GROQ_API_KEY", "gsk-secret-value")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-secret-value")
    real = httpx.Client

    def handler(request):
        if "groq" in str(request.url):
            return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})
        return httpx.Response(401, json={"error": {"message": "bad key"}})

    monkeypatch.setattr("content_machine.router.openai_compatible.httpx.Client",
                        lambda *a, **k: real(*a, **{**k, "transport": httpx.MockTransport(handler)}))
    rows = {name: (ok, detail) for name, ok, detail in diagnostics.check_keys()}
    assert rows["groq"][0] is True and "key works" in rows["groq"][1]
    assert rows["openrouter"][0] is False and "OPENROUTER_API_KEY" in rows["openrouter"][1]
    assert "secret-value" not in repr(rows)
