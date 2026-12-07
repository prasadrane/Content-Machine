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


WORKFLOW_MODE_ENV = "CONTENT_MACHINE_WORKFLOW_MODE"
LOCAL_OWNER_ENV = "CONTENT_MACHINE_LOCAL_OWNER_ID"
WORKFLOW_AI_ENV = "CONTENT_MACHINE_WORKFLOW_AI"


def local_defaults(env=None) -> dict[str, str]:
    """Settings `serve` fills in for a local (non-hosted) run when unset.

    Without them the Workflow tab answers 503 'workflow authentication is not
    configured'. trusted_local still accepts loopback requests only and is
    refused on hosted deployments (workflow/access.py).
    """
    env = os.environ if env is None else env
    hosted = "VERCEL" in env or (env.get("CONTENT_MACHINE_DEPLOYMENT_MODE") or "").strip().lower() == "hosted"
    if hosted:
        return {}
    defaults = {}
    if not (env.get(WORKFLOW_MODE_ENV) or "").strip():
        defaults[WORKFLOW_MODE_ENV] = "trusted_local"
    if not (env.get(LOCAL_OWNER_ENV) or "").strip():
        defaults[LOCAL_OWNER_ENV] = "local-owner"
    if not (env.get(WORKFLOW_AI_ENV) or "").strip() and ai_status(env)["ready"]:
        defaults[WORKFLOW_AI_ENV] = "1"  # configured router: free providers, relay fallback
    return defaults


def apply_local_defaults() -> dict[str, str]:
    applied = local_defaults()
    os.environ.update(applied)
    return applied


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
    mode = (env.get(WORKFLOW_MODE_ENV) or "").strip() or local_defaults(env).get(WORKFLOW_MODE_ENV, "")
    rows.append(("Workflow tab", bool(mode), f"{mode} mode" + ("" if env.get(WORKFLOW_MODE_ENV) else " (set by serve)")
                 if mode else "hosted: needs sign-in configuration (docs/implementation/hosted-auth-setup.md)"))
    rows.append(("Web UI build", UI_INDEX.exists(),
                 "ui/dist present" if UI_INDEX.exists() else "missing: cd ui && npm install && npm run build"))
    rows.append(("Data folder", True, str(home_root())))
    return rows


def check_keys(env=None) -> list[tuple[str, bool, str]]:
    """One tiny live call per configured free provider (uses a little quota).

    Returns (provider, ok, detail). Never includes key values or model text.
    """
    import re

    from content_machine.router.base import ModelError, ProviderError
    from content_machine.router.free_providers import FAST, free_routes

    env = os.environ if env is None else env
    rows = []
    for name, route in free_routes(env).items():
        try:
            route.adapter.complete(FAST, "Reply with the single word OK.", max_tokens=5, timeout_s=20)
            rows.append((name, True, f"key works ({route.adapter.aliases.get(FAST, FAST)})"))
        except ProviderError as error:
            match = re.search(r"HTTP (\d{3})", str(error))
            status = int(match.group(1)) if match else None
            if status in (401, 403):
                detail = f"key rejected (HTTP {status}); check {' + '.join(route.adapter.provider.env_vars)}"
            elif status == 429:
                detail = "key accepted but rate-limited right now (HTTP 429); try again in a minute"
            elif status == 404:
                detail = "model not found (HTTP 404); set a current model with the *_MODEL_FAST override"
            elif status:
                detail = f"provider error (HTTP {status}); try again later"
            else:
                detail = "could not reach the provider; check your connection"
            rows.append((name, status == 429, detail))
        except ModelError:
            rows.append((name, True, "key works (the test answer was empty, which is fine)"))
        except Exception as error:  # noqa: BLE001 - report, never crash doctor
            rows.append((name, False, f"unexpected {type(error).__name__}"))
    return rows
