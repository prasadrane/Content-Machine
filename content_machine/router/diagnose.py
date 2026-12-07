"""Turn an AllRoutesFailed into one plain sentence a user can act on.

Only route names and HTTP status codes are read from the attempt log, so no
key, prompt or provider text can leak into the message.
"""
from __future__ import annotations

import re

from .base import AllRoutesFailed

_STATUS = re.compile(r"HTTP (\d{3})|status[_ ]code[=: ]+(\d{3})|Error code: (\d{3})")
_RELAY_KEY = "ANTHROPIC_AUTH_TOKEN"


def _key_vars(route: str) -> str:
    try:
        from .free_providers import REGISTRY
        for provider in REGISTRY:
            if provider.name == route:
                return " + ".join(provider.env_vars)
    except Exception:  # noqa: BLE001 - diagnosis must never raise
        pass
    return _RELAY_KEY


def _status(message: str) -> int | None:
    match = _STATUS.search(message or "")
    if not match:
        return None
    return int(next(group for group in match.groups() if group))


def find_routing_failure(error: BaseException | None) -> AllRoutesFailed | None:
    """The AllRoutesFailed in an exception's cause/context chain, if any."""
    seen = set()
    while error is not None and id(error) not in seen:
        if isinstance(error, AllRoutesFailed):
            return error
        seen.add(id(error))
        error = error.__cause__ or error.__context__
    return None


def explain(error: AllRoutesFailed) -> tuple[str, str]:
    """(code, detail) for a routing failure; detail names providers, never keys."""
    attempts = [(route, msg) for _, route, msg in error.errors]
    if not attempts or all("route not configured" in msg for _, msg in attempts):
        return ("ai_not_configured",
                "No AI provider is configured. Add a free key to .env (for example GROQ_API_KEY), "
                "restart, and run `python -m content_machine doctor`.")
    routes = list(dict.fromkeys(route for route, msg in attempts if "route not configured" not in msg))
    statuses = {route: _status(msg) for route, msg in attempts}
    names = ", ".join(routes)
    if all(statuses.get(r) in (401, 403) for r in routes):
        keys = ", ".join(dict.fromkeys(_key_vars(r) for r in routes))
        return ("ai_key_rejected",
                f"{names} rejected the API key (HTTP {statuses[routes[0]]}). Check {keys} in .env, "
                "restart, and run `python -m content_machine doctor`.")
    if all(statuses.get(r) == 429 for r in routes):
        return ("ai_rate_limited",
                f"Free AI quota is used up for now ({names}). Wait a minute and retry, "
                "or add another free provider key for fallback.")
    if all(any(w in msg.lower() for w in ("network", "timed out", "timeout", "connection")) for _, msg in attempts):
        return ("ai_unreachable", f"Could not reach {names}. Check your internet connection and retry.")
    summary = "; ".join(
        f"{r}: HTTP {statuses[r]}" if statuses.get(r) else f"{r}: unusable answer" for r in routes)
    return ("ai_all_failed",
            f"Every AI provider failed ({summary}). Retry, or add another free provider key for fallback.")
