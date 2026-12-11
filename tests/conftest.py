"""Shared pytest fixtures that keep the suite hermetic and offline.

``_no_ambient_ai_credentials``: a developer's real .env must not change routing.

``_offline_dns``: the RSS SSRF guard (``connectors.rss.validate_feed_url``)
resolves feed hosts through ``connectors.rss._resolve_host``. Without this
fixture every test that posts a feed URL such as ``https://example.com/feed``
would hit real DNS. Only that one lookup is faked: faking the global
``socket.getaddrinfo`` would also redirect provider clients to the fake address.
The fake returns IP literals unchanged (so private/loopback rejection tests stay
meaningful), maps ``localhost`` to 127.0.0.1, and resolves every other name to a
public test address. Tests that need specific answers patch
``rss._resolve_host`` themselves, which overrides this fixture. Set
``CONTENT_MACHINE_REAL_DNS=1`` to disable the fake (live checks only).
"""

import ipaddress
import os
import socket

import pytest

_AI_ENV = (
    "CONTENT_MACHINE_AI", "CONTENT_MACHINE_AI_PROVIDERS",
    "GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY",
    "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN",
    "GEMINI_MODEL_STRONG", "GEMINI_MODEL_FAST", "GROQ_MODEL_STRONG", "GROQ_MODEL_FAST",
    "OPENROUTER_MODEL_STRONG", "OPENROUTER_MODEL_FAST",
)

_PUBLIC_TEST_ADDR = "93.184.216.34"


@pytest.fixture(autouse=True)
def _no_ambient_ai_credentials(monkeypatch):
    for name in _AI_ENV:
        monkeypatch.delenv(name, raising=False)


def _fake_getaddrinfo(host, port, *args, **kwargs):
    host_text = str(host).strip("[]")
    try:
        addr = ipaddress.ip_address(host_text)
    except ValueError:
        addr = ipaddress.ip_address(
            "127.0.0.1" if host_text.lower() == "localhost" else _PUBLIC_TEST_ADDR
        )
    family = socket.AF_INET6 if addr.version == 6 else socket.AF_INET
    sockaddr = (str(addr), port or 0, 0, 0) if addr.version == 6 else (str(addr), port or 0)
    return [(family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", sockaddr)]


@pytest.fixture(autouse=True)
def _offline_dns(monkeypatch):
    if os.environ.get("CONTENT_MACHINE_REAL_DNS") != "1":
        # String target: imported on first use, after test modules have set
        # CONTENT_MACHINE_HOME, so conftest does not change import order.
        monkeypatch.setattr("content_machine.connectors.rss._resolve_host", _fake_getaddrinfo)
    yield
