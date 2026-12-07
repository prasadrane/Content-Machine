"""First-live-run smoke test: the real agent graph, real runtime providers,
real free-provider router and the real OpenAI-compatible adapter, with only
the HTTP transport faked.

The fake "model" reads the JSON schema each prompt asks for and answers with
a minimal valid instance, so this catches prompt/schema/adapter mismatches
that injected fakes (tests/test_agent.py) cannot. It also checks that a bad
key surfaces as a clear, key-free failure instead of a hang or a 500.
"""
import json
import re
import unittest

import httpx
from langgraph.checkpoint.memory import InMemorySaver

from content_machine.api.app import app
from content_machine.workflow.access import resolve_principal
from content_machine.workflow.schemas import Principal
from workflow_action_fixtures import ActionApiFixture

_UNSET = object()
DRAFT = ("I watched a bounded queue push back on producers in a local experiment. "
         "The lesson: make overload visible early instead of hiding it in buffers.")


def _resolve(schema, root):
    while "$ref" in schema:
        schema = root["$defs"][schema["$ref"].split("/")[-1]]
    if "anyOf" in schema:
        options = [s for s in schema["anyOf"] if s.get("type") != "null"]
        schema = options[0] if options else {"type": "null"}
    if "allOf" in schema and len(schema["allOf"]) == 1:
        schema = {**schema["allOf"][0], **{k: v for k, v in schema.items() if k != "allOf"}}
    return schema


def instance(schema, root=None, name=""):
    """A minimal value that satisfies a Pydantic-generated JSON schema."""
    root = root or schema
    schema = _resolve(schema, root)
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return schema["enum"][0]
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        props = schema.get("properties", {})
        return {key: instance(props[key], root, key) for key in props}
    if kind == "array":
        count = max(schema.get("minItems", 1), 1)
        return [instance(schema.get("items", {"type": "string"}), root, name) for _ in range(count)]
    if kind in ("number", "integer"):
        low = schema.get("minimum", schema.get("exclusiveMinimum", 0))
        high = schema.get("maximum", schema.get("exclusiveMaximum", low + 10))
        value = min(max(8, low), high)
        return int(value) if kind == "integer" else float(value)
    if kind == "boolean":
        return False
    if kind == "null":
        return None
    text = f"{name or 'value'}: overload should be visible early"
    length = schema.get("minLength", 1)
    text = (text + " ") * (length // len(text) + 1) if len(text) < length else text
    return text[: schema.get("maxLength", len(text))].strip() or "x" * length


class FakeModel:
    """Answers chat completions like a free-tier provider would."""

    def __init__(self, status=200):
        self.status = status
        self.calls = []

    def __call__(self, request):
        body = json.loads(request.content)
        prompt = body["messages"][-1]["content"]
        self.calls.append(body["model"])
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "invalid api key"}})
        match = re.search(r"matching this JSON schema \(no code fences, no commentary\):\n(\{.*\})\s*$",
                          prompt, re.S)
        content = json.dumps(instance(json.loads(match.group(1)))) if match else DRAFT
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


class LivePathSmokeTest(ActionApiFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        for name in ("agent_planner", "agent_researcher", "agent_grounder", "workflow_generator",
                     "workflow_reviewer", "agent_checkpointer"):
            previous = getattr(app.state, name, _UNSET)
            if hasattr(app.state, name):
                delattr(app.state, name)  # real runtime providers, not injected fakes
            self.addCleanup(self._restore, name, previous)
        app.state.agent_checkpointer = InMemorySaver()
        app.dependency_overrides[resolve_principal] = lambda: Principal(owner_id="own_A", mode="trusted_local")
        self.addCleanup(app.dependency_overrides.pop, resolve_principal, None)
        self.env = {"GROQ_API_KEY": "gsk-test", "CONTENT_MACHINE_WORKFLOW_AI": "1",
                    "CONTENT_MACHINE_AI": "auto"}
        created = self.fixture._post({"title": "Queues", "destination": "linkedin", "format": "linkedin_post"})
        self.item_id = created.json()["item"]["item_id"]
        context = {"notes": "Observed backpressure in a local experiment. Bounded queues pushed back on "
                            "producers instead of growing memory.",
                   "experience": None, "interpretation": None, "preference_snapshot_id": None, "sources": []}
        self.assertEqual(self.fixture._patch(self.item_id, {"expected_revision": 1, "context": context})
                         .status_code, 200)

    @staticmethod
    def _restore(name, value):
        if value is _UNSET:
            if hasattr(app.state, name):
                delattr(app.state, name)
        else:
            setattr(app.state, name, value)

    def _with_model(self, model):
        from unittest.mock import patch

        real_client = httpx.Client

        def client(*args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(model)
            return real_client(*args, **kwargs)

        patches = [patch.dict("os.environ", self.env),
                   patch("content_machine.router.openai_compatible.httpx.Client", client)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def _drive(self, max_rounds=40):
        run = self.client.post(f"/api/workflow/agent/items/{self.item_id}/runs",
                               json={"auto_approve_brief": True, "ask_author": False, "max_revisions": 1})
        self.assertEqual(run.status_code, 201, run.text)
        run_id = run.json()["run"]["run_id"]
        view = run.json()
        for _ in range(max_rounds):
            status = view["run"]["status"]
            if status not in ("running",):
                return view
            response = self.client.post(f"/api/workflow/agent/runs/{run_id}/advance", json={"max_steps": 4})
            self.assertEqual(response.status_code, 200, response.text)
            view = response.json()
        self.fail(f"run did not settle: {view['run']['status']}")

    def test_full_run_through_real_router_and_adapter_reaches_approval(self):
        model = FakeModel()
        self._with_model(model)
        view = self._drive()
        self.assertEqual(view["run"]["status"], "ready_for_approval", json.dumps(view, default=str)[:2000])
        self.assertTrue(model.calls, "no provider call was made")
        self.assertEqual(set(model.calls), {"llama-3.3-70b-versatile", "llama-3.1-8b-instant"})
        item = self.client.get(f"/api/workflow/items/{self.item_id}").json()["item"]
        self.assertGreater(item["working_revision"], 1)  # the draft was saved as a new version

    def test_bad_key_fails_clearly_without_leaking_it(self):
        model = FakeModel(status=401)
        self._with_model(model)
        view = self._drive()
        self.assertEqual(view["run"]["status"], "failed")
        self.assertEqual(view["run"]["error"]["code"], "ai_key_rejected")
        self.assertIn("GROQ_API_KEY", view["run"]["error"]["detail"])
        text = json.dumps(view, default=str)
        self.assertNotIn("gsk-test", text)
        self.assertLessEqual(len(model.calls), 6)  # fails over, then stops; no retry storm

    def test_rate_limit_parks_the_run_for_a_retry(self):
        self._with_model(FakeModel(status=429))
        view = self._drive()
        self.assertEqual(view["run"]["status"], "waiting_for_quota")


if __name__ == "__main__":
    unittest.main()
