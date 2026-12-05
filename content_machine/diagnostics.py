"""Setup diagnostics shared by `doctor`, `serve` and /api/meta.

Reports names and booleans only; never a key, token or URL value.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
UI_INDEX = REPO_ROOT / "ui" / "dist" / "index.html"

FREE_KEY_HELP = (
    "Add at least one free key to .env (copy .env.example): GROQ_API_KEY "
    "(console.groq.com/keys), GEMINI_API_KEY (aistudio.google.com/apikey), "
    "OPENROUTER_API_KEY (openrouter.ai/keys), or CLOUDFLARE_ACCOUNT_ID + "
    "CLOUDFLARE_API_TOKEN."
)


def ai_status(env=None) -> dict:
    """Which AI path a request would take right now."""
    from content_machine.config import ai_mode_setting, load_config
    from content_machine.router.free_providers import available_providers

    env = os.environ if env is None else env
    providers = [p.name for p in available_providers(env)]
    cfg = load_config()
    relay = [
        name for name, rc in cfg.routes.items()
        if rc.protocol == "messages"
        and (env.get(rc.base_url_env, "") if rc.base_url_env else rc.base_url)
        and ((env.get(rc.auth_token_env, "") if rc.auth_token_env else rc.auth_token)
             or (env.get(rc.api_key_env, "") if rc.api_key_env else rc.api_key))
    ]
    demo = env.get("DEMO_MODE") == "1" and bool(env.get("GEMINI_API_KEY"))
    if demo:
        active = "gemini"
    elif cfg.ai_mode == "free":
        active = "free"
    else:
        active = "relay"
    ready = bool(providers) if active in ("free", "gemini") else bool(relay)
    return {
        "setting": ai_mode_setting(),
        "active": active,
        "free_providers": providers,
        "relay_routes": relay,
        "ready": ready,
    }


def describe_ai(status: dict) -> str:
    if status["active"] == "gemini":
        return "AI: demo mode (Gemini only)"
    if status["active"] == "free":
        chain = ", ".join(status["free_providers"] + [f"{r} (paid fallback)" for r in status["relay_routes"]])
        return f"AI: free providers -> {chain}"
    if status["relay_routes"]:
        return "AI: paid relay (" + ", ".join(status["relay_routes"]) + ")"
    return "AI: NOT CONFIGURED. " + FREE_KEY_HELP


def checks(env=None) -> list[tuple[str, bool, str]]:
    """(label, ok, detail) rows; a failed row needs action from the user."""
    env = os.environ if env is None else env
    from content_machine.storage.paths import home_root

    rows = []
    py_ok = sys.version_info >= (3, 11)
    rows.append(("Python 3.11+", py_ok, sys.version.split()[0]))
    env_file = Path.cwd() / ".env"
    rows.append((".env file", env_file.exists(),
                 str(env_file) if env_file.exists() else "missing: cp .env.example .env"))
    status = ai_status(env)
    rows.append(("AI provider", status["ready"], describe_ai(status)))
    rows.append(("Web UI build", UI_INDEX.exists(),
                 "ui/dist present" if UI_INDEX.exists() else "missing: cd ui && npm install && npm run build"))
    rows.append(("Data folder", True, str(home_root())))
    return rows
