"""Regression tests for local-server hardening (CORS, SSRF, LinkedIn, lessons errors)."""

from __future__ import annotations

import os
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi.testclient import TestClient

from content_machine.connectors import rss as rss_mod
from content_machine.connectors.linkedin_public import normalize_linkedin_target


def _client():
    from content_machine.api.app import app
    return TestClient(app)


def _addrinfo(ip):
    return lambda *a, **k: [(2, 1, 6, "", (ip, 0))]


# --- 1. CORS ---------------------------------------------------------------

def test_cors_blocks_foreign_origin_and_allows_local():
    c = _client()
    hdr = {"Access-Control-Request-Method": "POST"}
    r = c.options("/api/oracle/run", headers={**hdr, "Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers
    r = c.options("/api/oracle/run", headers={**hdr, "Origin": "http://127.0.0.1:8080"})
    assert r.headers["access-control-allow-origin"] == "http://127.0.0.1:8080"
    r = c.options("/api/oracle/run", headers={**hdr, "Origin": "http://localhost:5174"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5174"


def test_cors_env_override(monkeypatch):
    from content_machine.api.app import _cors_origins
    monkeypatch.setenv("CONTENT_MACHINE_CORS_ORIGINS", "http://a.test, http://b.test")
    assert _cors_origins() == ["http://a.test", "http://b.test"]


# --- 2. RSS SSRF -----------------------------------------------------------

@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://169.254.169.254/", "file:///etc/passwd"])
def test_oracle_run_rejects_unsafe_feed_urls(url):
    with patch("content_machine.api.app._make_router"), patch("content_machine.api.app._make_db"):
        r = _client().post("/api/oracle/run", json={"rss_urls": [url], "no_persist": True})
    assert r.status_code == 422


def test_scan_stream_post_rejects_unsafe_feed_url():
    with patch("content_machine.api.app._make_router"):
        r = _client().post(
            "/api/oracle/scan-stream", json={"rss_urls": ["http://127.0.0.1/"], "no_persist": True}
        )
    assert r.status_code == 422


def test_public_host_allowed():
    with patch.object(rss_mod, "_resolve_host", _addrinfo("93.184.216.34")):
        rss_mod.validate_feed_url("https://example.com/feed")


def test_private_opt_out(monkeypatch):
    monkeypatch.setenv("CONTENT_MACHINE_ALLOW_PRIVATE_FEEDS", "1")
    rss_mod.validate_feed_url("http://127.0.0.1/feed")


def test_redirect_to_private_ip_refused():
    resp = MagicMock(status_code=302, headers={"Location": "http://169.254.169.254/latest"})

    def gai(host, *a, **k):
        return [(2, 1, 6, "", ("169.254.169.254" if host.startswith("169") else "93.184.216.34", 0))]

    with patch.object(rss_mod, "_resolve_host", gai), \
         patch.object(rss_mod.requests, "get", return_value=resp) as g:
        with pytest.raises(ValueError):
            rss_mod.RSSConnector(url="https://example.com/feed").fetch()
    assert g.call_count == 1
    assert g.call_args.kwargs["allow_redirects"] is False


# --- 3. LinkedIn URL host --------------------------------------------------

def test_normalize_linkedin_rejects_foreign_host():
    for bad in ("https://evil.example/in/x", "http://169.254.169.254/", "https://linkedin.com.evil.example/in/x"):
        with pytest.raises(ValueError):
            normalize_linkedin_target(bad)


def test_normalize_linkedin_accepts_linkedin_hosts_and_slugs():
    assert normalize_linkedin_target("https://WWW.LinkedIn.com/in/bob") == \
        "https://WWW.LinkedIn.com/in/bob/recent-activity/all/"
    assert normalize_linkedin_target("https://linkedin.com/company/acme").endswith("/company/acme/posts/")
    assert normalize_linkedin_target("bob") == "https://www.linkedin.com/in/bob/recent-activity/all/"


# --- 4. LinkedIn cookie ----------------------------------------------------

def test_env_cookie_does_not_add_feed_connector(monkeypatch):
    monkeypatch.setenv("LINKEDIN_LI_AT", "cookie")
    from content_machine.api import app as appmod
    with patch.object(appmod, "_make_router"), patch.object(appmod, "LinkedInConnector") as LI, \
         patch("content_machine.bootstrap.build_oracle_components", return_value=(MagicMock(), MagicMock())):
        appmod._build_oracle_components(appmod.OracleRunRequest(github_repos=["a/b"], no_persist=True))
    LI.assert_not_called()


def test_scan_stream_get_ignores_linkedin_li_at_param():
    with patch("content_machine.api.app._stream_oracle_scan") as s:
        s.return_value = MagicMock()
        _client().get("/api/oracle/scan-stream?github_repos=a/b&linkedin_li_at=SECRET&no_persist=true")
    req = s.call_args.args[0]
    assert req.linkedin_li_at is None


# --- 6. Lessons error mapping ---------------------------------------------

@pytest.mark.parametrize("exc,code", [(LookupError("no rule"), 404), (ValueError("bad state"), 409)])
@pytest.mark.parametrize("action", ["approve", "reject"])
def test_lessons_routes_map_errors(exc, code, action):
    with patch("content_machine.api.app._make_db"), patch("content_machine.api.app.LessonsStore") as S:
        getattr(S.return_value, action).side_effect = exc
        r = _client().post(f"/api/lessons/7/{action}")
    assert r.status_code == code
    assert r.json()["detail"] == str(exc)


def test_lessons_custom_auto_approve_maps_error():
    with patch("content_machine.api.app._make_db"), patch("content_machine.api.app.LessonsStore") as S:
        S.return_value.propose.return_value = MagicMock(rule_id=3, inserted=True, is_conflict=False)
        S.return_value.approve.side_effect = ValueError("cap exceeded")
        r = _client().post("/api/lessons/custom", json={"rule_text": "x", "auto_approve": True})
    assert r.status_code == 409


def test_lessons_custom_duplicate_auto_approve_does_not_approve():
    with patch("content_machine.api.app._make_db"), patch("content_machine.api.app.LessonsStore") as S:
        S.return_value.propose.return_value = MagicMock(
            rule_id=3, inserted=False, is_conflict=True, conflict_rule_id=3, merge_required=False
        )
        r = _client().post("/api/lessons/custom", json={"rule_text": "x", "auto_approve": True})
    assert r.status_code == 200
    S.return_value.approve.assert_not_called()
    assert r.json()["is_conflict"] is True and r.json()["conflict_rule_id"] == 3


# --- 5/6. CLI --------------------------------------------------------------

def _run_main(m, *argv):
    with patch.object(sys, "argv", ["content_machine", *argv]):
        with pytest.raises(SystemExit) as e:
            m.main()
    return e.value.code


def test_cli_oracle_linkedin_appends_connector():
    import content_machine.__main__ as m
    with patch.object(m, "LinkedInConnector") as LI, patch.object(m, "_make_db"), \
         patch("content_machine.config.load_config"):
        LI.return_value.fetch.return_value = MagicMock(items=[])
        rc = _run_main(m, "oracle", "--linkedin", "feed", "--fetch-only")
    LI.assert_called_once()
    assert LI.call_args.kwargs["profile"] is None
    assert rc == 0


def test_cli_oracle_linkedin_value_error(capsys):
    import content_machine.__main__ as m
    with patch.object(m, "LinkedInConnector", side_effect=ValueError("no cookie")), \
         patch.object(m, "_make_db"), patch("content_machine.config.load_config"):
        rc = _run_main(m, "oracle", "--linkedin", "bob")
    assert rc == 1
    assert "no cookie" in capsys.readouterr().err


def test_cli_lessons_non_int_id(capsys):
    import content_machine.__main__ as m
    with patch.object(m, "_make_db"), patch.object(m, "LessonsStore"):
        rc = _run_main(m, "lessons", "approve", "abc")
    assert rc != 0
    assert "integer" in capsys.readouterr().err


@pytest.mark.parametrize("exc", [LookupError("missing"), ValueError("invalid")])
def test_cli_lessons_store_errors(exc, capsys):
    import content_machine.__main__ as m
    with patch.object(m, "_make_db"), patch.object(m, "LessonsStore") as S:
        S.return_value.reject.side_effect = exc
        rc = _run_main(m, "lessons", "reject", "5")
    assert rc == 1
    assert str(exc) in capsys.readouterr().err


def test_unresolvable_feed_host_refused():
    """A name that does not resolve must not pass validation (it could resolve
    to a private address later, at fetch time)."""
    import socket

    def gai(*_a, **_k):
        raise socket.gaierror("no such host")

    with patch.object(rss_mod, "_resolve_host", gai):
        with pytest.raises(ValueError, match="does not resolve"):
            rss_mod.validate_feed_url("https://no-such-host.invalid/feed")


def test_offline_dns_fake_is_scoped_to_feed_validation():
    """conftest fakes DNS only for the feed-URL guard. Faking the global
    socket.getaddrinfo sent every other client (relay, httpx) to a public
    test address, where real connections hung until they timed out."""
    import socket

    assert socket.getaddrinfo.__module__ == "socket"
    assert rss_mod._resolve_host("example.com", 443)[0][4][0] == "93.184.216.34"
