"""Buffer scheduling: GraphQL client (MockTransport) and local-only routes."""
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import httpx
import pytest

from content_machine.publishing import buffer
from content_machine.api.app import app
from content_machine.workflow.access import resolve_principal
from content_machine.workflow.schemas import Principal
from workflow_action_fixtures import ActionApiFixture

CHANNELS = [
    {"id": "li-1", "name": "Prasad LinkedIn", "service": "linkedin", "type": "profile"},
    {"id": "ig-1", "name": "IG personal", "service": "instagram", "type": "profile"},
]


class FakeBuffer:
    """Records GraphQL calls and answers like api.buffer.com."""

    def __init__(self, create=None, status=200):
        self.calls, self.create, self.status = [], create, status

    def __call__(self, request):
        body = json.loads(request.content)
        self.calls.append({"auth": request.headers.get("authorization"), **body})
        if self.status != 200:
            return httpx.Response(self.status, json={})
        q = body["query"]
        if "organizations" in q:
            return httpx.Response(200, json={"data": {"account": {"organizations": [{"id": "org-1", "name": "Me"}]}}})
        if "channels(" in q:
            return httpx.Response(200, json={"data": {"channels": CHANNELS}})
        data = self.create or {"post": {"id": "post-9", "dueAt": "2030-01-01T15:00:00.000Z", "status": "scheduled"}}
        return httpx.Response(200, json={"data": {"createPost": data}})

    def creates(self):
        return [c["variables"]["input"] for c in self.calls if "createPost" in c["query"]]


def client(fake):
    return buffer.BufferClient("buf-key", transport=httpx.MockTransport(fake))


def test_lists_channels_with_bearer_key_and_reminder_flag():
    fake = FakeBuffer()
    found = client(fake).channels()
    assert [c.id for c in found] == ["li-1", "ig-1"]
    assert fake.calls[0]["auth"] == "Bearer buf-key"
    assert fake.calls[1]["variables"] == {"organizationId": "org-1"}
    assert found[0].scheduling_type == "automatic"
    assert found[1].scheduling_type == "notification"
    assert found[1].as_json()["reminder_only"] is True


def test_queue_and_custom_schedule_inputs():
    fake = FakeBuffer()
    c = client(fake)
    li, ig = c.channels()
    assert c.schedule(li, "Hello", "queue")["post_id"] == "post-9"
    when = datetime(2030, 1, 1, 9, 0, tzinfo=timezone(timedelta(hours=-6)))
    c.schedule(ig, "Hello", "scheduled", when)
    queued, timed = fake.creates()
    assert queued == {"text": "Hello", "channelId": "li-1", "mode": "addToQueue", "schedulingType": "automatic"}
    assert timed["mode"] == "customScheduled" and timed["dueAt"] == "2030-01-01T15:00:00.000Z"
    assert timed["schedulingType"] == "notification"


def test_rejects_past_or_naive_times():
    with pytest.raises(ValueError):
        buffer.utc_iso(datetime.now(timezone.utc) - timedelta(minutes=1))
    with pytest.raises(ValueError):
        buffer.utc_iso(datetime(2030, 1, 1))


def test_mutation_error_and_http_errors_are_readable_without_key():
    li = buffer.Channel("li-1", "x", "linkedin", "profile", "Me")
    with pytest.raises(buffer.BufferError) as raised:
        client(FakeBuffer(create={"message": "Queue is full"})).schedule(li, "Hi", "queue")
    assert "Queue is full" in str(raised.value)
    for status, code in [(401, 401), (429, 429), (500, 502)]:
        with pytest.raises(buffer.BufferError) as raised:
            client(FakeBuffer(status=status)).channels()
        assert raised.value.status == code and "buf-key" not in str(raised.value)


def test_missing_key_is_not_configured():
    assert not buffer.configured({})
    with pytest.raises(buffer.BufferNotConfigured):
        buffer.BufferClient.from_env({})


class BufferRoutesTest(ActionApiFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        app.dependency_overrides[resolve_principal] = lambda: Principal(owner_id="own_A", mode="trusted_local")
        self.addCleanup(app.dependency_overrides.pop, resolve_principal, None)
        self.fake = FakeBuffer()
        real = buffer.BufferClient
        env = patch.dict("os.environ", {"BUFFER_API_KEY": "buf-key"})
        env.start()
        self.addCleanup(env.stop)
        factory = patch.object(buffer.BufferClient, "from_env",
                               classmethod(lambda cls, env=None: real("buf-key", transport=httpx.MockTransport(self.fake))))
        factory.start()
        self.addCleanup(factory.stop)

    def approved(self):
        item, text = self.saved_item()
        approved = self._approve(item["item_id"], 2, [text], "buffer-approve")
        self.assertEqual(approved.status_code, 200, approved.text)
        body = approved.json()
        return item["item_id"], body["version"]["version_id"], body["approval"]["artifact_digest"], text

    def post(self, item_id, version_id, **body):
        return self.client.post(f"/api/workflow/items/{item_id}/exports/{version_id}/buffer", json=body)

    def test_schedules_exact_approved_text_only(self):
        item_id, version_id, digest, text = self.approved()
        r = self.post(item_id, version_id, channel_ids=["li-1"], mode="queue", artifact_digest=digest)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["results"][0]["ok"], True)
        self.assertEqual([c["text"] for c in self.fake.creates()], [text])

    def test_stale_digest_or_unknown_channel_sends_nothing(self):
        item_id, version_id, digest, _ = self.approved()
        r = self.post(item_id, version_id, channel_ids=["li-1"], mode="queue", artifact_digest="sha256:" + "0" * 64)
        self.assertEqual(r.json()["code"], "buffer_stale_approval")
        r = self.post(item_id, version_id, channel_ids=["nope"], mode="queue", artifact_digest=digest)
        self.assertEqual(r.json()["code"], "buffer_unknown_channel")
        r = self.post(item_id, version_id, channel_ids=["li-1"], mode="scheduled", artifact_digest=digest,
                      due_at="2001-01-01T00:00:00Z")
        self.assertEqual(r.json()["code"], "buffer_invalid_time")
        self.assertEqual(self.fake.creates(), [])

    def test_unapproved_version_cannot_be_scheduled(self):
        item, _ = self.saved_item()
        r = self.post(item["item_id"], "not-an-approved-version", channel_ids=["li-1"], mode="queue",
                      artifact_digest="sha256:" + "0" * 64)
        self.assertGreaterEqual(r.status_code, 400)
        self.assertEqual(self.fake.creates(), [])

    def test_channels_route_and_not_configured(self):
        r = self.client.get("/api/workflow/buffer/channels")
        self.assertEqual([c["id"] for c in r.json()["channels"]], ["li-1", "ig-1"])
        with patch.dict("os.environ", {"BUFFER_API_KEY": ""}):
            r = self.client.get("/api/workflow/buffer/channels")
            self.assertEqual(r.json()["configured"], False)
            item_id, version_id, digest, _ = self.approved()
            r = self.post(item_id, version_id, channel_ids=["li-1"], mode="queue", artifact_digest=digest)
            self.assertEqual(r.status_code, 409)

    def test_hosted_or_signed_in_principals_cannot_use_buffer(self):
        app.dependency_overrides[resolve_principal] = lambda: Principal(owner_id="own_A", mode="hosted_verified")
        self.assertEqual(self.client.get("/api/workflow/buffer/channels").status_code, 404)
        app.dependency_overrides[resolve_principal] = lambda: Principal(owner_id="own_A", mode="trusted_local")
        with patch.dict("os.environ", {"CONTENT_MACHINE_DEPLOYMENT_MODE": "hosted"}):
            self.assertEqual(self.client.get("/api/workflow/buffer/channels").status_code, 404)
        self.assertEqual(self.fake.calls, [])
