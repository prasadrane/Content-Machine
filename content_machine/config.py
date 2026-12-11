"""Application config loader.

config.json holds routing, model, and threshold settings. It never holds
secrets: routes reference environment variables by name; adapters resolve
them at construction time.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import BaseModel, Field

SKIP_DOTENV_ENV = "CONTENT_MACHINE_SKIP_DOTENV"


def load_local_env() -> bool:
    """Load the nearest .env into os.environ (existing values win); True if it held any.

    CONTENT_MACHINE_SKIP_DOTENV=1 turns this off. tests/conftest.py sets it so
    a developer's .env can't change routing or reach a real provider.
    """
    if os.environ.get(SKIP_DOTENV_ENV) == "1":
        return False
    try:
        from dotenv import load_dotenv
    except ImportError:
        return False
    return load_dotenv()


load_local_env()


DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"


class RouteConfig(BaseModel):
    protocol: str = "messages"  # "messages" (Anthropic protocol) | "openai" (future)
    base_url_env: str | None = None
    api_key_env: str | None = None        # sent as x-api-key
    auth_token_env: str | None = None     # sent as Authorization: Bearer (relay bearer tokens)
    account_id_env: str | None = None    # Cloudflare account identifier, resolved server-side
    base_url: str | None = None  # non-secret override; env wins when set
    api_key: str | None = None   # avoid in practice; env-var reference preferred
    auth_token: str | None = None


class ModelsConfig(BaseModel):
    writer: str = "qwen3.8-max"
    scanner: str = "qwen3.8-flash"
    video_long: str = "qwen3.8-max"
    council: dict[str, str] = Field(default_factory=dict)


class ThresholdsConfig(BaseModel):
    idea_gate: float = 8.0
    idea_margin: float = 0.5
    idea_samples: int = 3
    council_min_score_raw: float = 9.0
    council_margin: float = 0.3
    council_max_iterations: int = 3
    normalization_min_samples: int = 30
    # council gate calibration (see council/gate.py): "raw" | "normalized" | "auto"
    # Gate mode: "raw" (default, legacy absolute gate) | "normalized" (z-gate,
    # falls back to raw until judges have normalization_min_samples history) |
    # "auto" (normalized when available). Default stays "raw" deliberately:
    # flipping to z>=0.0 would silently lower the pass bar to ~50th percentile
    # once samples accumulate — opt in per council/gate.py after calibration.
    council_gate_mode: str = "raw"
    council_min_score_z: float = 0.0
    preferred_max_latency_s: float = 90.0


class FeedConfig(BaseModel):
    url: str
    name: str | None = None
    category: str = "general"
    enabled: bool = True
    max_age_days: int | None = None
    max_items: int | None = None


def get_category_default_max_age_days(category: str) -> int:
    """Return empirically verified default age window in days based on publication cadence."""
    cat = (category or "").lower()
    if "company" in cat:
        return 30  # Slow-cadence engineering blogs (Stripe, Netflix, Dropbox, Spotify)
    if "newsletter" in cat or "podcast" in cat:
        return 14  # Deep-dive weekly/biweekly essays & episodes
    if "community" in cat or "tech" in cat:
        return 7   # High-frequency developer communities & aggregators (HN, dev.to, lobsters)
    return 10


class AppConfig(BaseModel):

    routes: dict[str, RouteConfig] = Field(default_factory=dict)
    route_models: dict[str, list[str]] = Field(default_factory=dict)  # model glob -> route names
    models: ModelsConfig = Field(default_factory=ModelsConfig)
    thresholds: ThresholdsConfig = Field(default_factory=ThresholdsConfig)
    rss_feeds: list[FeedConfig] = Field(default_factory=list)
    # Set by load_config(), never read from config.json:
    # "relay" = routes/models exactly as configured; "free" = free providers
    # first (see router/free_providers.py), relay routes kept as a fallback.
    ai_mode: str = Field(default="relay", exclude=True)
    # free-strong/free-fast -> the configured relay model, for the fallback.
    relay_model_map: dict[str, str] = Field(default_factory=dict, exclude=True)



DEMO_FLASH_MODEL = "gemini-2.5-flash"


def _apply_demo_overrides(cfg: "AppConfig") -> "AppConfig":
    """DEMO_MODE=1 + GEMINI_API_KEY: gemini-only routes on flash models."""
    import os

    if os.environ.get("DEMO_MODE") != "1" or not os.environ.get("GEMINI_API_KEY"):
        return cfg
    cfg.routes = dict(cfg.routes)
    cfg.routes.setdefault(
        "gemini", RouteConfig(protocol="gemini", api_key_env="GEMINI_API_KEY")
    )
    cfg.route_models = {"*": ["gemini"]}
    cfg.models.writer = DEMO_FLASH_MODEL
    cfg.models.scanner = DEMO_FLASH_MODEL
    cfg.models.video_long = DEMO_FLASH_MODEL
    cfg.models.council = {slot: DEMO_FLASH_MODEL for slot in cfg.models.council}
    return cfg


AI_MODE_ENV = "CONTENT_MACHINE_AI"


def ai_mode_setting() -> str:
    """CONTENT_MACHINE_AI: 'auto' (default), 'free' or 'relay'."""
    import os

    value = (os.environ.get(AI_MODE_ENV) or "auto").strip().lower()
    return value if value in {"auto", "free", "relay"} else "auto"


def _apply_free_overrides(cfg: "AppConfig") -> "AppConfig":
    """Prefer free providers; keep configured relay routes as a paid fallback.

    'auto' switches only when at least one free provider has credentials, so an
    existing relay-only setup keeps working unchanged. 'relay' never switches.
    """
    mode = ai_mode_setting()
    if mode == "relay":
        return cfg
    from content_machine.router.free_providers import FAST, STRONG, apply_free_models, free_ai_available

    if mode == "auto" and not free_ai_available():
        return cfg
    cfg.relay_model_map = {STRONG: cfg.models.writer, FAST: cfg.models.scanner}
    apply_free_models(cfg)
    cfg.ai_mode = "free"
    return cfg


def _demo_active() -> bool:
    import os

    return os.environ.get("DEMO_MODE") == "1" and bool(os.environ.get("GEMINI_API_KEY"))


def _finalize(cfg: "AppConfig") -> "AppConfig":
    return _apply_demo_overrides(cfg) if _demo_active() else _apply_free_overrides(cfg)


def load_config(path: str | Path | None = None) -> AppConfig:
    p = Path(path) if path else DEFAULT_CONFIG_PATH
    if not p.exists():
        return _finalize(AppConfig())
    data = json.loads(p.read_text(encoding="utf-8"))
    return _finalize(AppConfig.model_validate(data))
