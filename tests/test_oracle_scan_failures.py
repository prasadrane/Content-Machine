"""A scan must report failures: dead AI providers, bad profiles, dead feeds."""

from __future__ import annotations

import socket
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import content_machine.__main__ as cli
from content_machine.connectors import rss as rss_mod
from content_machine.connectors.base import ConnectorItem, ConnectorResult
from content_machine.oracle.oracle import OracleOrchestrator
from content_machine.oracle.scorer import ScoredIdea
from content_machine.router.base import AllRoutesFailed

RATE_LIMITED = AllRoutesFailed([("m", "groq", "HTTP 429 quota")])


def _client():
    from content_machine.api.app import app
    return TestClient(app)


def _item(title):
    return ConnectorItem(title=title, url=f"https://example.com/{title}", body="", source="rss",
                         fetched_at=datetime.now(timezone.utc))


def _orchestrator(outcomes):
    """``outcomes`` maps an item title to an exception, or None for a pass."""
    connector = MagicMock()
    connector.fetch.return_value = ConnectorResult(source="rss", items=[_item(t) for t in outcomes])
    scorer = MagicMock()

    def score(item):
        if outcomes[item.title] is not None:
            raise outcomes[item.title]
        return ScoredIdea(item=item, samples=[], median_composite=9.0, verdict="pass")

    scorer.score_item.side_effect = score
    return OracleOrchestrator(connectors=[connector], scorer=scorer)


def _unresolvable(*dead):
    def resolve(host, port):
        if host in dead:
            raise socket.gaierror("no such host")
        return [(2, 1, 6, "", ("93.184.216.34", port))]
    return patch.object(rss_mod, "_resolve_host", resolve)


# --- every AI provider failing ----------------------------------------------

def test_scan_raises_when_every_item_fails_on_ai_providers():
    orch = _orchestrator({"a": RATE_LIMITED, "b": RATE_LIMITED})
    with pytest.raises(AllRoutesFailed):
        orch.run()
    assert orch.scorer.score_item.call_count == 2  # a later item may recover


def test_scan_keeps_results_when_only_some_items_fail():
    orch = _orchestrator({"a": RATE_LIMITED, "b": None})
    assert [r.item.title for r in orch.run()] == ["b"]


def _with_orchestrator(orch):
    return patch("content_machine.api.app._build_oracle_components", return_value=(orch, orch.connectors))


def test_run_endpoint_explains_provider_failure():
    with _with_orchestrator(_orchestrator({"a": RATE_LIMITED})):
        r = _client().post("/api/oracle/run", json={"rss_urls": ["https://example.com/f"]})
    assert r.status_code == 503
    assert "quota" in r.json()["detail"]


def test_scan_stream_ends_with_error_not_complete():
    with _with_orchestrator(_orchestrator({"a": RATE_LIMITED})):
        r = _client().post("/api/oracle/scan-stream", json={"rss_urls": ["https://example.com/f"]})
    assert "event: error" in r.text and "quota" in r.text
    assert "event: complete" not in r.text


def test_cli_scan_explains_provider_failure(capsys):
    orch = _orchestrator({"a": RATE_LIMITED})
    with patch.object(cli, "_make_router"), patch.object(cli, "_build_oracle_components", return_value=(orch, None)), \
            patch("sys.argv", ["cm", "oracle", "--rss", "https://example.com/f", "--no-persist"]):
        with pytest.raises(SystemExit) as stopped:
            cli.main()
    assert stopped.value.code == 1
    assert "quota" in capsys.readouterr().err


# --- LinkedIn profile that is not on LinkedIn -------------------------------

@pytest.mark.parametrize("path", ["/api/oracle/run", "/api/oracle/scan-stream"])
def test_non_linkedin_profile_is_a_client_error(path):
    client = TestClient(_client().app, raise_server_exceptions=False)
    with patch("content_machine.api.app._make_router"), \
            patch("content_machine.connectors.linkedin.LinkedInSessionManager") as manager:
        manager.return_value.get_valid_cookie.return_value = None
        r = client.post(path, json={"linkedin_profiles": ["https://evil.example/in/x"], "no_persist": True})
    assert r.status_code == 422
    assert "Not a LinkedIn URL" in r.json()["detail"]


# --- one feed host that does not resolve ------------------------------------

def _build(urls):
    from content_machine.api.app import OracleRunRequest, _build_oracle_components
    with patch("content_machine.api.app._make_router"):
        return _build_oracle_components(OracleRunRequest(rss_urls=urls, no_persist=True))[1]


def test_unresolvable_feed_does_not_block_the_others():
    with _unresolvable("dead.example"):
        connectors = _build(["https://dead.example/f", "https://ok.example/f"])
    assert [c.url for c in connectors] == ["https://dead.example/f", "https://ok.example/f"]


def test_unresolvable_feed_is_still_refused_when_fetched():
    with _unresolvable("dead.example"), patch.object(rss_mod.requests, "get") as get:
        with pytest.raises(ValueError, match="does not resolve"):
            rss_mod.RSSConnector(url="https://dead.example/f").fetch()
    get.assert_not_called()


def test_scan_is_refused_when_no_source_resolves():
    with _unresolvable("dead.example"), patch("content_machine.api.app._make_router"):
        r = _client().post("/api/oracle/run", json={"rss_urls": ["https://dead.example/f"], "no_persist": True})
    assert r.status_code == 422
    assert "dead.example" in r.json()["detail"]


def test_private_feed_still_blocks_the_scan():
    with patch("content_machine.api.app._make_router"):
        r = _client().post("/api/oracle/run", json={
            "rss_urls": ["https://example.com/f", "http://127.0.0.1/f"], "no_persist": True})
    assert r.status_code == 422


def test_scan_stream_names_the_unreachable_feed():
    orch = _orchestrator({"a": None})
    orch.connectors[0].url = "https://dead.example/f"
    orch.connectors[0].unreachable = "Feed host does not resolve: dead.example"
    with _with_orchestrator(orch):
        r = _client().post("/api/oracle/scan-stream", json={"rss_urls": ["https://dead.example/f"]})
    assert "does not resolve: dead.example" in r.text
    assert "event: complete" in r.text
