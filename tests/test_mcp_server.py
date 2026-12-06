"""The MCP server drives the real API: agent runs, pauses, results. No approve or publish tools."""
import asyncio
import json
import unittest

from test_agent import AgentFixture

from content_machine.mcp_server import build_server


class _AsyncTestClient:
    """Async facade over the fixture's TestClient, matching the httpx.AsyncClient calls we use."""

    def __init__(self, client):
        self._client = client

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def request(self, method, path, *, json=None, headers=None):
        return self._client.request(method, path, json=json, headers=headers or {})


def _result(raw):
    if isinstance(raw, tuple):
        structured = raw[1]
        return structured.get("result", structured)
    return json.loads(raw[0].text)


class McpServerTest(AgentFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.server = build_server(lambda: _AsyncTestClient(self.client))

    def call(self, name, **arguments):
        return _result(asyncio.run(self.server.call_tool(name, arguments)))

    def test_exposes_drafting_tools_but_never_approval_or_publishing(self):
        names = {tool.name for tool in asyncio.run(self.server.list_tools())}
        self.assertEqual(names, {"list_content", "create_content", "run_agent", "continue_run",
                                 "get_run", "add_results", "results_summary"})
        self.assertFalse(any(word in name for name in names
                             for word in ("approve", "schedule", "publish", "export", "post")))

    def test_create_content_saves_notes_and_sources(self):
        created = self.call("create_content", title="Retries", destination="linkedin",
                            format="linkedin_post", notes="Backoff with jitter cut our pager noise.",
                            experience="I ran the rollout.",
                            sources=[{"url": "https://example.com/retries", "title": "Retries",
                                      "excerpt": "Jitter spreads retries out."}])
        self.assertTrue(created["item_id"])
        item = self.client.get(f"/api/workflow/items/{created['item_id']}").json()["item"]
        self.assertEqual(item["context"]["notes"], "Backoff with jitter cut our pager noise.")
        self.assertEqual(item["context"]["experience"], "I ran the rollout.")
        self.assertEqual(item["context"]["sources"][0]["excerpt"], "Jitter spreads retries out.")
        titles = [i["title"] for i in self.call("list_content")]
        self.assertIn("Retries", titles)

    def test_run_stops_at_brief_then_finishes_after_author_approves(self):
        paused = self.call("run_agent", item_id=self.item_id)
        self.assertEqual(paused["status"], "waiting_for_input")
        self.assertEqual(paused["waiting_for"], "approve_brief")
        self.assertIsNotNone(paused["brief"])

        done = self.call("continue_run", run_id=paused["run_id"], action="approve")
        if done["waiting_for"] == "author_questions":
            self.assertTrue(done["questions"][0]["question"])
            done = self.call("continue_run", run_id=paused["run_id"], action="skip")
        self.assertEqual(done["status"], "ready_for_approval")
        self.assertEqual(done["draft"], ["Revised draft about bounded queues."])
        self.assertIn("approve it in the Content Machine app", done["next"])
        # The agent never approves: the item still has no approval.
        item = self.client.get(f"/api/workflow/items/{self.item_id}").json()
        self.assertIsNone(item["approval"])
        timeline = self.call("get_run", run_id=paused["run_id"])["timeline"]
        self.assertTrue(any(line.startswith("plan:") for line in timeline))

    def test_results_flow_back_into_the_summary(self):
        recorded = self.call("add_results", item_id=self.item_id,
                             metrics={"impressions": 1000, "reactions": 40, "comments": 10})
        self.assertEqual(recorded["engagement_rate"], 5.0)
        summary = self.call("results_summary")
        self.assertEqual(summary["posts_with_results"], 1)

    def test_api_errors_surface_as_tool_errors(self):
        from mcp.server.fastmcp.exceptions import ToolError
        with self.assertRaises(ToolError):
            asyncio.run(self.server.call_tool("get_run", {"run_id": "run_missing"}))


class McpCliTest(unittest.TestCase):
    def test_refuses_a_non_local_api(self):
        from content_machine.__main__ import _cmd_mcp

        class Args:
            api = "https://example.com"
        self.assertEqual(_cmd_mcp(Args()), 2)


if __name__ == "__main__":
    unittest.main()
