"""Keep tests hermetic: a developer's real .env must not change routing."""
import pytest

_AI_ENV = (
    "CONTENT_MACHINE_AI", "CONTENT_MACHINE_AI_PROVIDERS",
    "GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY",
    "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN",
    "GEMINI_MODEL_STRONG", "GEMINI_MODEL_FAST", "GROQ_MODEL_STRONG", "GROQ_MODEL_FAST",
    "OPENROUTER_MODEL_STRONG", "OPENROUTER_MODEL_FAST",
)


@pytest.fixture(autouse=True)
def _no_ambient_ai_credentials(monkeypatch):
    for name in _AI_ENV:
        monkeypatch.delenv(name, raising=False)
