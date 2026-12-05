"""Feedback loop: ratings, manual results, screenshot reading with confirmation,
performance memory for the planner and edit similarity after approval."""
import json
import unittest

import httpx

from content_machine.api.app import app
from content_machine.feedback import performance, vision
from test_agent import BRIEF, AgentFixture
from workflow_action_fixtures import ActionApiFixture

_UNSET = object()


def _restore(name, value):
    if value is _UNSET:
        if hasattr(app.state, name):
            delattr(app.state, name)
    else:
        setattr(app.state, name, value)


class FeedbackApiTest(ActionApiFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(_restore, "feedback_vision", getattr(app.state, "feedback_vision", _UNSET))
        self.item = self.fixture._create_item()
        self.base = f"/api/workflow/feedback/items/{self.item['item_id']}"

    def test_rating_and_manual_metrics_are_confirmed_and_summarised(self):
        rated = self.client.post(self.base + "/rating", json={"target": "draft", "value": 1, "note": "sounds like me"})
        self.assertEqual(rated.status_code, 200, rated.text)
        added = self.client.post(self.base + "/metrics", json={"metrics": {
            "impressions": 2000, "reactions": 60, "comments": 20}}).json()
        self.assertEqual(added["results"]["engagement_rate"], 4.0)
        self.assertEqual(added["results"]["rating"], 1.0)
        self.assertTrue(all(e["confirmed"] for e in added["events"]))

    def test_rejects_unknown_or_negative_metrics(self):
        self.assertEqual(self.client.post(self.base + "/metrics", json={"metrics": {"likes_lol": 3}}).status_code, 422)
        self.assertEqual(self.client.post(self.base + "/metrics", json={"metrics": {"reach": -1}}).status_code, 422)

    def test_screenshot_readings_wait_for_confirmation(self):
        app.state.feedback_vision = lambda image, mime: {
            "platform": "linkedin", "post_excerpt": "We capped our queue",
            "readings": [{"metric": "impressions", "value": 1200, "confidence": 0.95},
                         {"metric": "reactions", "value": 48, "confidence": 0.4}]}
        shot = self.client.post(self.base + "/screenshot", files={"file": ("a.png", b"\x89PNG fake", "image/png")})
        self.assertEqual(shot.status_code, 200, shot.text)
        body = shot.json()
        self.assertFalse(any(r["confirmed"] for r in body["readings"]))
        # Unconfirmed readings do not count as results.
        self.assertEqual(self.client.get(self.base).json()["results"], {})
        confirmed = self.client.post(f"/api/workflow/feedback/batches/{body['batch_id']}/confirm",
                                     json={"values": {"impressions": 1200, "reactions": 84}}).json()
        self.assertEqual(confirmed["results"]["reactions"], 84)
        self.assertEqual(confirmed["results"]["engagement_rate"], 7.0)
        again = self.client.post(f"/api/workflow/feedback/batches/{body['batch_id']}/confirm",
                                 json={"values": {"impressions": 1}})
        self.assertEqual(again.status_code, 409)

    def test_rejected_reading_is_dropped(self):
        app.state.feedback_vision = lambda image, mime: {
            "platform": "x", "post_excerpt": "",
            "readings": [{"metric": "impressions", "value": 900, "confidence": 0.9},
                         {"metric": "reposts", "value": 7, "confidence": 0.3}]}
        body = self.client.post(self.base + "/screenshot", files={"file": ("a.png", b"img", "image/png")}).json()
        result = self.client.post(f"/api/workflow/feedback/batches/{body['batch_id']}/confirm",
                                  json={"values": {"impressions": 900, "reposts": None}}).json()
        self.assertEqual(result["results"], {"impressions": 900.0})

    def test_vision_unavailable_and_bad_upload_are_clear_errors(self):
        def unavailable(image, mime):
            raise vision.VisionUnavailable("Reading screenshots needs GEMINI_API_KEY.")
        app.state.feedback_vision = unavailable
        response = self.client.post(self.base + "/screenshot", files={"file": ("a.png", b"img", "image/png")})
        self.assertEqual((response.status_code, response.json()["code"]), (503, "vision_unavailable"))
        app.state.feedback_vision = vision.extract
        response = self.client.post(self.base + "/screenshot", files={"file": ("a.gif", b"img", "image/gif")})
        self.assertEqual(response.status_code, 422)

    def test_feedback_is_owner_scoped(self):
        self.client.post(self.base + "/rating", json={"target": "post", "value": -1})
        self.fixture._as(self.fixture.b)
        self.assertEqual(self.client.get(self.base).status_code, 404)
        self.assertEqual(self.client.get("/api/workflow/feedback/summary").json()["items"], [])


class VisionAdapterTest(unittest.TestCase):
    def test_parses_readings_and_drops_unknown_metrics(self):
        captured = {}

        def handler(request):
            captured["body"] = json.loads(request.content)
            captured["key"] = request.headers["x-goog-api-key"]
            text = json.dumps({"platform": "linkedin", "post_excerpt": "Queues",
                               "readings": [{"metric": "Impressions", "value": 1500, "confidence": 0.9},
                                            {"metric": "vibes", "value": 3, "confidence": 0.9}]})
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

        result = vision.extract(b"png-bytes", "image/png", api_key="k", transport=httpx.MockTransport(handler))
        self.assertEqual(result["readings"], [{"metric": "impressions", "value": 1500.0, "confidence": 0.9}])
        parts = captured["body"]["contents"][0]["parts"]
        self.assertEqual(parts[1]["inlineData"]["mimeType"], "image/png")
        self.assertEqual(captured["key"], "k")

    def test_missing_key_and_http_errors_are_unavailable(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            with self.assertRaises(vision.VisionUnavailable):
                vision.extract(b"x", "image/png")
        failing = httpx.MockTransport(lambda request: httpx.Response(429))
        with self.assertRaises(vision.VisionUnavailable):
            vision.extract(b"x", "image/png", api_key="k", transport=failing)
        with self.assertRaises(ValueError):
            vision.extract(b"x" * (vision.MAX_IMAGE_BYTES + 1), "image/png", api_key="k")


class PerformanceTest(unittest.TestCase):
    def test_edit_similarity(self):
        self.assertEqual(performance.edit_similarity(["same text"], ["same text"]), 1.0)
        self.assertLess(performance.edit_similarity(["a b c d"], ["completely different"]), 0.5)

    def test_planner_context_ranks_by_engagement(self):
        data = {"top": [{"title": "A", "angle": "x", "results": {"engagement_rate": 7.0, "impressions": 900}}],
                "bottom": [{"title": "B", "angle": "y", "results": {"engagement_rate": 0.5}}]}
        context = performance.planner_context(data)
        self.assertEqual([(c["result"], c["title"]) for c in context], [("did_well", "A"), ("did_poorly", "B")])


class AgentUsesFeedbackTest(AgentFixture, unittest.TestCase):
    def test_planner_receives_past_results_and_summary_reports_edit_similarity(self):
        self.scores = [9.5]
        seen = {}
        original = app.state.agent_planner

        def planner(snapshot, **kwargs):
            seen["performance"] = kwargs.get("performance")
            return original(snapshot)

        app.state.agent_planner = planner
        past = self.fixture._create_item()
        self.client.post(f"/api/workflow/feedback/items/{past['item_id']}/metrics",
                         json={"metrics": {"impressions": 1000, "reactions": 50}})
        run_id = self.start(auto_approve_brief=True, ask_author=False)
        view = self.advance(run_id, steps=20)
        self.assertEqual(view["run"]["status"], "ready_for_approval", view["run"]["error"])
        self.assertEqual(seen["performance"][0]["result"], "did_well")
        self.assertEqual(seen["performance"][0]["engagement_rate"], 5.0)
        self.assertIn("past posts", view["events"][0]["data"]["summary"])

        item = self._item(self.item_id)
        edited = [item["artifact"]["segments"][0] + " One more line from me."]
        saved = self.fixture._patch(self.item_id, {"expected_revision": item["working_revision"],
                                                   "artifact": {"segments": edited}})
        self.assertEqual(saved.status_code, 200, saved.text)
        revision = saved.json()["item"]["working_revision"]
        approved = self._approve(self.item_id, revision, edited, "approve-edited")
        self.assertEqual(approved.status_code, 200, approved.text)
        summary = self.client.get("/api/workflow/feedback/summary").json()
        self.assertEqual(summary["agent_posts_approved"], 1)
        self.assertLess(summary["mean_edit_similarity"], 1.0)
        self.assertGreater(summary["mean_edit_similarity"], 0.5)
        mine = next(i for i in summary["items"] if i["item_id"] == self.item_id)
        self.assertEqual(mine["angle"], BRIEF["angle"])


if __name__ == "__main__":
    unittest.main()


class FeedbackHostedTest(ActionApiFixture, unittest.TestCase):
    def test_hosted_deployment_is_refused_clearly(self):
        from unittest.mock import patch
        item = self.fixture._create_item()
        with patch("content_machine.feedback.routes._hosted_deployment", return_value=True):
            response = self.client.get(f"/api/workflow/feedback/items/{item['item_id']}")
        self.assertEqual((response.status_code, response.json()["code"]), (503, "feedback_unavailable_hosted"))
