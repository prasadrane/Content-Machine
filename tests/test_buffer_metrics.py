"""Pulling post results from Buffer into confirmed feedback."""
import json
import unittest
from unittest.mock import patch

import httpx

from content_machine.api.app import app
from content_machine.publishing import buffer
from content_machine.workflow.access import resolve_principal
from content_machine.workflow.schemas import Principal
from test_buffer import CHANNELS
from workflow_action_fixtures import ActionApiFixture


class MetricsBuffer:
    def __init__(self):
        self.updated_at = "2030-01-02T00:00:00Z"
        self.metrics = [{"type": "impressions", "name": "Impressions", "value": 1500, "unit": "count"},
                        {"type": "reactions", "name": "Reactions", "value": 45, "unit": "count"},
                        {"type": "engagementRate", "name": "Engagement rate", "value": 4.1, "unit": "percentage"},
                        {"type": "favorites", "name": "Old", "value": 9, "unit": "count"}]
        self.queries = []

    def __call__(self, request):
        query = json.loads(request.content)["query"]
        self.queries.append(query)
        if "organizations" in query:
            return httpx.Response(200, json={"data": {"account": {"organizations": [{"id": "org-1", "name": "Me"}]}}})
        if "channels(" in query:
            return httpx.Response(200, json={"data": {"channels": CHANNELS}})
        if "createPost" in query:
            return httpx.Response(200, json={"data": {"createPost": {"post": {
                "id": "post-9", "dueAt": "2030-01-01T15:00:00.000Z", "status": "scheduled"}}}})
        return httpx.Response(200, json={"data": {"post": {"id": "post-9", "status": "sent",
                                                           "metrics": self.metrics,
                                                           "metricsUpdatedAt": self.updated_at}}})


class PostMetricsClientTest(unittest.TestCase):
    def test_maps_types_and_ignores_unknown(self):
        fake = MetricsBuffer()
        client = buffer.BufferClient("k", transport=httpx.MockTransport(fake))
        data = buffer.post_metrics(client, "post-9")
        self.assertEqual(data["metrics"], {"impressions": 1500.0, "reactions": 45.0, "engagement_rate": 4.1})
        self.assertIn('id: "post-9"', fake.queries[0])

    def test_rejects_unsafe_post_ids(self):
        with self.assertRaises(ValueError):
            buffer.post_metrics(buffer.BufferClient("k"), 'x" } evil { "')


class BufferSyncRouteTest(ActionApiFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        app.dependency_overrides[resolve_principal] = lambda: Principal(owner_id="own_A", mode="trusted_local")
        self.addCleanup(app.dependency_overrides.pop, resolve_principal, None)
        self.fake = MetricsBuffer()
        real = buffer.BufferClient
        env = patch.dict("os.environ", {"BUFFER_API_KEY": "buf-key"})
        env.start()
        self.addCleanup(env.stop)
        factory = patch.object(buffer.BufferClient, "from_env",
                               classmethod(lambda cls, env=None: real("buf-key", transport=httpx.MockTransport(self.fake))))
        factory.start()
        self.addCleanup(factory.stop)

    def test_schedule_then_pull_results_once_per_refresh(self):
        item, text = self.saved_item()
        body = self._approve(item["item_id"], 2, [text], "approve").json()
        sync_path = f"/api/workflow/feedback/items/{item['item_id']}/buffer-sync"
        self.assertEqual(self.client.post(sync_path).status_code, 409)  # nothing scheduled yet
        scheduled = self.client.post(
            f"/api/workflow/items/{item['item_id']}/exports/{body['version']['version_id']}/buffer",
            json={"channel_ids": ["li-1"], "mode": "queue", "artifact_digest": body["approval"]["artifact_digest"]})
        self.assertEqual(scheduled.status_code, 200, scheduled.text)
        first = self.client.post(sync_path).json()
        self.assertTrue(first["pulled"][0]["new"])
        self.assertEqual(first["results"]["impressions"], 1500.0)
        self.assertEqual(first["results"]["engagement_rate"], 4.1)
        again = self.client.post(sync_path).json()
        self.assertFalse(again["pulled"][0]["new"])
        self.assertEqual(sum(1 for e in again["events"] if e["metric"] == "impressions"), 1)
        self.fake.updated_at = "2030-01-03T00:00:00Z"
        self.fake.metrics[0]["value"] = 2100
        later = self.client.post(sync_path).json()
        self.assertEqual(later["results"]["impressions"], 2100.0)


if __name__ == "__main__":
    unittest.main()
