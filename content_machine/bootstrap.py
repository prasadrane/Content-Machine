"""Shared bootstrap factories for the CLI and the FastAPI backend.

Unifies the previously duplicated wiring in ``content_machine/__main__.py``
and ``content_machine/api/app.py``:

- :func:`make_router` — build a ModelRouter from an AppConfig (+ environment).
- :func:`make_db` — open the live SQLite database.
- :func:`build_oracle_components` — assemble IdeaScorer + OracleOrchestrator
  from config thresholds.

Both entry points keep thin module-level delegates (``_make_router``,
``_make_db``, ``_build_oracle_components``) that call into this module at
call time, so existing tests can keep monkeypatching their own module's
names.  Connector classes and the scorer/orchestrator classes are passed in
by the caller (as its own module-level names) so those patch points are
preserved too.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path
from typing import Any, Callable

from content_machine.config import AppConfig
from content_machine.router.base import ModelRouter, Route
from content_machine.router.messages_adapter import MessagesAdapter

logger = logging.getLogger(__name__)


class _MappedModels:
    """Translate free-strong/free-fast to the relay's own model names."""

    def __init__(self, adapter: Any, model_map: dict[str, str]):
        self.adapter = adapter
        self.model_map = dict(model_map)

    def complete(self, model, prompt, **kwargs):
        kwargs.pop("timeout_s", None)  # free-provider hint; the relay client has its own
        return self.adapter.complete(model=self.model_map.get(model, model), prompt=prompt, **kwargs)


def _relay_credentials(rc) -> tuple[str, str]:
    base_url = os.environ.get(rc.base_url_env, "") if rc.base_url_env else rc.base_url or ""
    auth_token = os.environ.get(rc.auth_token_env, "") if rc.auth_token_env else rc.auth_token or ""
    api_key = os.environ.get(rc.api_key_env, "") if rc.api_key_env else rc.api_key or ""
    return base_url, auth_token or api_key


def _make_free_router(cfg: AppConfig) -> ModelRouter:
    """Free providers first, then any configured relay as a paid fallback."""
    from content_machine.router.free_providers import free_routes

    routes: dict = dict(free_routes())
    for name, rc in cfg.routes.items():
        if rc.protocol != "messages" or name in routes:
            continue
        base_url, token = _relay_credentials(rc)
        if not base_url or not token:
            continue  # unconfigured relay placeholder: never a route
        adapter = MessagesAdapter(base_url=base_url, auth_token=token)
        routes[name] = Route(name=name, protocol=rc.protocol,
                             adapter=_MappedModels(adapter, cfg.relay_model_map))
    return ModelRouter(
        routes=routes,
        route_models={"*": list(routes)},
        preferred_max_latency_s=cfg.thresholds.preferred_max_latency_s,
        fallthrough_model_errors=True,
    )


def make_router(cfg: AppConfig) -> ModelRouter:
    """Build a ModelRouter from an already-loaded AppConfig / environment.

    In free mode (``cfg.ai_mode == "free"``, set by load_config) free
    providers are tried first and a configured relay is the last resort.
    """
    if cfg.ai_mode == "free":
        return _make_free_router(cfg)
    routes: dict = {}
    for name, rc in cfg.routes.items():
        base_url = os.environ.get(rc.base_url_env, "") if rc.base_url_env else rc.base_url or ""
        auth_token = os.environ.get(rc.auth_token_env, "") if rc.auth_token_env else rc.auth_token or ""
        api_key = os.environ.get(rc.api_key_env, "") if rc.api_key_env else rc.api_key or ""
        if rc.protocol == "cloudflare_workers_ai":
            account_id = os.environ.get(rc.account_id_env, "") if rc.account_id_env else ""
            if not account_id or not api_key:
                logger.warning("route %s: Cloudflare credentials unavailable; skipping", name)
                continue
            from content_machine.router.cloudflare_workers_ai import CloudflareWorkersAI

            adapter = CloudflareWorkersAI(account_id, api_key, timeout_s=30.0)
        elif rc.protocol == "gemini":
            key = api_key or auth_token
            if not key:
                logger.warning("route %s: gemini protocol without key; skipping", name)
                continue
            from content_machine.router.gemini import GeminiAdapter

            adapter = GeminiAdapter(api_key=key)
        else:
            adapter = MessagesAdapter(
                base_url=base_url,
                auth_token=auth_token or api_key,
            )
        routes[name] = Route(name=name, protocol=rc.protocol, adapter=adapter)

    return ModelRouter(
        routes=routes,
        route_models=cfg.route_models,
        preferred_max_latency_s=cfg.thresholds.preferred_max_latency_s,
    )


def make_db(path: str | Path | None = None, init: bool = True) -> sqlite3.Connection:
    """Open the live SQLite database (defaults to the storage/db.py location)."""
    from content_machine.storage.db import connect

    return connect(path, init=init)


def build_oracle_components(
    *,
    cfg: AppConfig,
    router: Any,
    db_conn: sqlite3.Connection | None,
    connectors: list,
    scorer_cls: Callable,
    orchestrator_cls: Callable,
) -> tuple:
    """Wire IdeaScorer + OracleOrchestrator from cfg thresholds.

    Returns ``(orchestrator, scorer)``.  ``scorer_cls`` / ``orchestrator_cls``
    are injected by each caller (its own module-level ``IdeaScorer`` /
    ``OracleOrchestrator`` names) so test monkeypatching of those call sites
    keeps working.
    """
    scorer = scorer_cls(
        router=router,
        scanner_model=cfg.models.scanner,
        n_samples=cfg.thresholds.idea_samples,
        idea_gate=cfg.thresholds.idea_gate,
        idea_margin=cfg.thresholds.idea_margin,
    )
    orch = orchestrator_cls(connectors=connectors, scorer=scorer, db_conn=db_conn)
    return orch, scorer
