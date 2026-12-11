"""Hardening regressions: health thread-safety, latency skip, adapter timeouts/fallbacks."""

from __future__ import annotations

import sys
import threading
from pathlib import Path

import anthropic
import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from content_machine.router import messages_adapter  # noqa: E402
from content_machine.router.base import EndpointHealth, ModelRouter, Route  # noqa: E402
from content_machine.schemas import CouncilScores  # noqa: E402

from test_router import FakeAdapter, make_router  # noqa: E402


def test_endpoint_health_concurrent_record_and_stats() -> None:
    h = EndpointHealth(window_s=0.001)  # tiny window forces constant pruning
    errors: list[BaseException] = []
    stop = threading.Event()

    def writer():
        try:
            while not stop.is_set():
                h.record(0.1, ok=True)
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    def reader():
        try:
            for _ in range(3000):
                h.recent_stats()
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    ws = [threading.Thread(target=writer) for _ in range(3)]
    rs = [threading.Thread(target=reader) for _ in range(3)]
    for t in ws + rs:
        t.start()
    for t in rs:
        t.join()
    stop.set()
    for t in ws:
        t.join()
    assert errors == []


def test_health_for_returns_single_object_across_threads() -> None:
    r = make_router({"r1": FakeAdapter({"m1": "ok"})})
    seen: list[EndpointHealth] = []
    barrier = threading.Barrier(8)

    def go():
        barrier.wait()
        seen.append(r._health_for("r1", "m1"))

    ts = [threading.Thread(target=go) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len({id(x) for x in seen}) == 1


def test_all_routes_over_latency_cap_still_tries_fastest() -> None:
    a1, a2 = FakeAdapter({"m1": "ok-r1"}), FakeAdapter({"m1": "ok-r2"})
    r = make_router({"r1": a1, "r2": a2}, preferred_max_latency_s=10.0)
    r._health_for("r1", "m1").record(95.0, ok=True)
    r._health_for("r2", "m1").record(40.0, ok=True)
    assert r.complete(["m1"], "p") == "ok-r2"  # lowest p50 attempted, not AllRoutesFailed
    assert a1.calls == []


def _adapter() -> messages_adapter.MessagesAdapter:
    return messages_adapter.MessagesAdapter(base_url="http://invalid.local", api_key="x")


def test_adapter_client_has_explicit_timeout_and_retries() -> None:
    c = _adapter()._client
    assert c.max_retries == messages_adapter.DEFAULT_SDK_MAX_RETRIES
    assert c.timeout == messages_adapter.DEFAULT_TIMEOUT_S


class _Resp:
    def __init__(self, text="hi"):
        self.content = [type("B", (), {"type": "text", "text": text})()]
        self.stop_reason = "end_turn"


def _bad_request(msg: str) -> anthropic.BadRequestError:
    resp = httpx.Response(400, request=httpx.Request("POST", "http://x"))
    return anthropic.BadRequestError(msg, response=resp, body=None)


def test_create_resends_without_thinking_only_on_400() -> None:
    a = _adapter()
    calls: list[dict] = []

    class M:
        def create(self, **kw):
            calls.append(kw)
            if len(calls) == 1:
                raise _bad_request("thinking unsupported")
            return _Resp("ok")

    a._client.messages = M()
    assert a.complete("m", "p") == "ok"
    assert len(calls) == 2 and "thinking" not in calls[1]


def test_create_does_not_resend_on_timeout() -> None:
    a = _adapter()
    calls: list[dict] = []

    class M:
        def create(self, **kw):
            calls.append(kw)
            raise anthropic.APITimeoutError(request=httpx.Request("POST", "http://x"))

    a._client.messages = M()
    with pytest.raises(Exception) as ei:
        a.complete("m", "p")
    assert len(calls) == 1
    assert type(ei.value).__name__ == "ProviderError"


@pytest.mark.parametrize("msg", ["prompt is too long for context length", "blocked by content policy"])
def test_plain_json_fallback_skipped_for_context_and_refusal_400(msg: str) -> None:
    a = _adapter()
    created: list[dict] = []

    class M:
        def parse(self, **kw):
            raise _bad_request(msg)

        def create(self, **kw):
            created.append(kw)
            return _Resp("{}")

    a._client.messages = M()
    with pytest.raises(Exception) as ei:
        a.complete("m", "p", schema=CouncilScores)
    assert created == []
    assert type(ei.value).__name__ == "ModelError"
