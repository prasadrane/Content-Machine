"""Editorial agent: routing policy, brief validation and the full HTTP run journey.

All offline: model providers are injected fakes and the LangGraph checkpointer
is in memory. The journey proves the agent plans, pauses for the brief, drafts,
reviews, revises once on low scores and stops at "ready for your approval"
without ever approving, and that failures park or fail the run honestly.
"""
import unittest

from langgraph.checkpoint.memory import InMemorySaver

from content_machine.agent.brief import BriefValidationError, validate_brief, writer_guidance
from content_machine.agent.policy import decide
from content_machine.api.app import app
from content_machine.council.loop import _composites
from content_machine.schemas import CouncilScores
from content_machine.workflow.errors import WorkflowError
from workflow_action_fixtures import ActionApiFixture

BRIEF = {
    "angle": "Bounded queues trade latency for stability",
    "audience": "Backend engineers",
    "key_points": ["Backpressure protects downstream services"],
    "claims": [{"text": "A bounded queue applies backpressure", "support": "source"},
               {"text": "We cut p99 by 40%", "support": "missing"}],
    "questions_for_author": ["Where did you see this in practice?"],
}


def advice_for(snapshot, score, actions=("Tighten the opening",)):
    judges = {slot: CouncilScores(narrative=score, velocity=score, depth=score, slop_purity=score,
                                  threshold_met=score >= 9, verdict="pass" if score >= 9 else "revise",
                                  required_actions=list(actions))
              for slot in ("a", "b", "c")}
    return {
        "actions": {"required_actions": list(actions) if score < 9 else [], "notes": []},
        "score_basis": {"input_version_id": snapshot.version_id, "normalized": None,
                        "raw": {"scale": [0, 10], "composite": _composites(judges),
                                "judges": {k: v.model_dump(mode="json") for k, v in judges.items()}}},
        "proposals": [],
    }


class PolicyTest(unittest.TestCase):
    def test_stops_when_gate_passed(self):
        self.assertEqual(decide([9.2], ["x"], gate=9.0, revisions_done=0).reason, "passed_gate")

    def test_revises_below_gate_with_actions(self):
        decision = decide([7.0], ["fix hook"], gate=9.0, revisions_done=0)
        self.assertEqual((decision.action, decision.reason), ("revise", "needs_revision"))

    def test_stops_at_revision_limit(self):
        self.assertEqual(decide([6.0, 7.0, 8.0], ["x"], gate=9.0, revisions_done=2).reason, "max_revisions")

    def test_stops_when_scores_stall(self):
        self.assertEqual(decide([7.0, 7.05], ["x"], gate=9.0, revisions_done=1).reason, "stalled")

    def test_stops_without_actions(self):
        self.assertEqual(decide([7.0], ["  "], gate=9.0, revisions_done=0).reason, "no_actions")

    def test_requires_a_composite(self):
        with self.assertRaises(ValueError):
            decide([], [], gate=9.0, revisions_done=0)


class BriefTest(unittest.TestCase):
    def test_validates_and_lists_unsupported_claims(self):
        guidance = writer_guidance(validate_brief(BRIEF), ["Cut the jargon"])
        self.assertEqual(guidance["brief"]["do_not_state_as_fact"], ["We cut p99 by 40%"])
        self.assertEqual(guidance["revision_requests"], ["Cut the jargon"])

    def test_rejects_malformed_brief(self):
        for bad in ({"angle": "x"}, "not json", {**BRIEF, "extra": 1},
                    {**BRIEF, "claims": [{"text": "t", "support": "rumour"}]}):
            with self.subTest(bad=bad), self.assertRaises(BriefValidationError):
                validate_brief(bad)

    def test_no_guidance_when_empty(self):
        self.assertIsNone(writer_guidance(None, None))


class AgentApiTest(ActionApiFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        for name in ("agent_planner", "workflow_generator", "workflow_reviewer", "agent_checkpointer"):
            self.addCleanup(self._restore, name, getattr(app.state, name, _UNSET))
        app.state.agent_checkpointer = InMemorySaver()
        self.planned = []
        self.guidance = []
        self.scores = [7.0, 9.4]
        self.drafts = ["First draft about bounded queues.", "Revised draft about bounded queues."]

        def planner(snapshot, **kwargs):
            self.planned.append(snapshot.context.notes)
            return BRIEF

        def generator(snapshot, guidance=None, **kwargs):
            self.guidance.append(guidance)
            return {"segments": [self.drafts[len(self.guidance) - 1]]}

        def reviewer(snapshot, **kwargs):
            return advice_for(snapshot, self.scores.pop(0))

        app.state.agent_planner = planner
        app.state.workflow_generator = generator
        app.state.workflow_reviewer = reviewer
        created = self.fixture._post({"title": "Queues", "destination": "linkedin", "format": "linkedin_post"})
        self.item_id = created.json()["item"]["item_id"]
        context = {"notes": "Observed backpressure in a local experiment.", "experience": None,
                   "interpretation": None, "preference_snapshot_id": None, "sources": []}
        saved = self.fixture._patch(self.item_id, {"expected_revision": 1, "context": context})
        self.assertEqual(saved.status_code, 200, saved.text)

    @staticmethod
    def _restore(name, value):
        if value is _UNSET:
            if hasattr(app.state, name):
                delattr(app.state, name)
        else:
            setattr(app.state, name, value)

    def start(self, **options):
        response = self.client.post(f"/api/workflow/agent/items/{self.item_id}/runs", json=options)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["run"]["run_id"]

    def advance(self, run_id, steps=1, **extra):
        response = self.client.post(f"/api/workflow/agent/runs/{run_id}/advance",
                                    json={"max_steps": steps, **extra})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_full_run_plans_pauses_revises_and_stops_before_approval(self):
        run_id = self.start()
        view = self.advance(run_id)
        self.assertEqual(view["run"]["status"], "running")
        self.assertEqual([e["node"] for e in view["events"]], ["plan"])
        self.assertEqual(view["brief"]["angle"], BRIEF["angle"])
        self.assertEqual(self.planned, ["Observed backpressure in a local experiment."])

        view = self.advance(run_id)
        self.assertEqual(view["run"]["status"], "waiting_for_input")
        self.assertEqual(view["pending_input"]["kind"], "approve_brief")
        # Advancing while waiting does nothing and calls no model.
        self.assertEqual(self.advance(run_id)["run"]["status"], "waiting_for_input")
        self.assertEqual(self.guidance, [])

        resumed = self.client.post(f"/api/workflow/agent/runs/{run_id}/resume",
                                   json={"action": "approve", "max_steps": 20})
        self.assertEqual(resumed.status_code, 200, resumed.text)
        view = resumed.json()
        self.assertEqual(view["run"]["status"], "ready_for_approval")
        self.assertEqual(view["composites"], [7.0, 9.4])
        self.assertEqual(view["outcome"]["reason"], "passed_gate")
        nodes = [e["node"] for e in view["events"] if e["kind"] == "step"]
        self.assertEqual(nodes, ["plan", "brief_gate", "draft", "review", "route",
                                 "draft", "review", "route", "finish"])
        # Draft 1 got the brief; draft 2 also got the council's notes.
        self.assertEqual(self.guidance[0]["brief"]["do_not_state_as_fact"], ["We cut p99 by 40%"])
        self.assertNotIn("revision_requests", self.guidance[0])
        self.assertEqual(self.guidance[1]["revision_requests"], ["Tighten the opening"])
        item = self._item(self.item_id)
        self.assertEqual(item["artifact"]["segments"], [self.drafts[1]])
        self.assertIsNone(item["active_approval_id"])  # the agent never approves
        # Finished runs are inert.
        self.assertEqual(self.advance(run_id)["run"]["status"], "ready_for_approval")

    def test_auto_approve_brief_runs_straight_through(self):
        self.scores = [9.5]
        run_id = self.start(auto_approve_brief=True)
        view = self.advance(run_id, steps=20)
        self.assertEqual(view["run"]["status"], "ready_for_approval")
        self.assertEqual(len(self.guidance), 1)

    def test_edited_brief_is_validated_and_used(self):
        self.scores = [9.5]
        run_id = self.start()
        self.advance(run_id, steps=2)
        bad = self.client.post(f"/api/workflow/agent/runs/{run_id}/resume",
                               json={"action": "edit", "brief": {"angle": "x"}})
        self.assertEqual(bad.status_code, 422, bad.text)
        edited = {**BRIEF, "angle": "Queues are a product decision"}
        view = self.client.post(f"/api/workflow/agent/runs/{run_id}/resume",
                                json={"action": "edit", "brief": edited, "max_steps": 20}).json()
        self.assertEqual(view["run"]["status"], "ready_for_approval")
        self.assertEqual(self.guidance[0]["brief"]["angle"], "Queues are a product decision")

    def test_cancel_at_brief(self):
        run_id = self.start()
        self.advance(run_id, steps=2)
        view = self.client.post(f"/api/workflow/agent/runs/{run_id}/resume",
                                json={"action": "cancel", "max_steps": 5}).json()
        self.assertEqual(view["run"]["status"], "cancelled")
        self.assertEqual(self.guidance, [])

    def test_quota_error_parks_then_retries_with_fresh_request_ids(self):
        self.scores = [9.5]
        calls = {"n": 0}
        original = app.state.workflow_generator

        def flaky(snapshot, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise WorkflowError(429, "guest_budget_exhausted", "Free AI quota used up for today.")
            return original(snapshot, **kwargs)

        app.state.workflow_generator = flaky
        run_id = self.start(auto_approve_brief=True)
        view = self.advance(run_id, steps=20)
        self.assertEqual(view["run"]["status"], "waiting_for_quota")
        self.assertEqual(view["run"]["error"]["code"], "guest_budget_exhausted")
        self.assertEqual(view["run"]["attempt"], 1)
        view = self.advance(run_id, steps=20)
        self.assertEqual(view["run"]["status"], "ready_for_approval")
        self.assertEqual(calls["n"], 2)

    def test_step_failure_fails_run_and_retry_resumes(self):
        self.scores = [9.5]

        def broken(snapshot, **kwargs):
            return {"segments": []}  # invalid artifact

        good = app.state.workflow_generator
        app.state.workflow_generator = broken
        run_id = self.start(auto_approve_brief=True)
        view = self.advance(run_id, steps=20)
        self.assertEqual(view["run"]["status"], "failed")
        refused = self.client.post(f"/api/workflow/agent/runs/{run_id}/advance", json={})
        self.assertEqual(refused.status_code, 409)
        app.state.workflow_generator = good
        view = self.advance(run_id, steps=20, retry=True)
        self.assertEqual(view["run"]["status"], "ready_for_approval")

    def test_runs_are_owner_scoped(self):
        run_id = self.start()
        self.fixture._as(self.fixture.b)
        self.assertEqual(self.client.get(f"/api/workflow/agent/runs/{run_id}").status_code, 404)
        self.assertEqual(self.client.post(f"/api/workflow/agent/runs/{run_id}/advance", json={}).status_code, 404)
        self.assertEqual(self.client.post(f"/api/workflow/agent/items/{self.item_id}/runs", json={}).status_code, 404)

    def test_list_runs_for_item(self):
        first = self.start()
        listed = self.client.get(f"/api/workflow/agent/items/{self.item_id}/runs").json()["runs"]
        self.assertEqual([run["run_id"] for run in listed], [first])

    def test_missing_planner_fails_run_with_clear_code(self):
        app.state.agent_planner = None
        run_id = self.start()
        view = self.advance(run_id)
        self.assertEqual(view["run"]["status"], "failed")
        self.assertEqual(view["run"]["error"]["code"], "agent_planner_unavailable")


_UNSET = object()


if __name__ == "__main__":
    unittest.main()


class LeaseTest(unittest.TestCase):
    def test_second_claim_is_refused_until_released_or_expired(self):
        import sqlite3
        from content_machine.agent import storage
        from content_machine.workflow.schemas import Principal

        conn = sqlite3.connect(":memory:")
        owner = Principal(owner_id="own_A", mode="trusted_local")
        run = storage.create_run(conn, owner, "item_1", {"auto_approve_brief": False})
        storage.claim_lease(conn, owner, run["run_id"], now=100.0)
        with self.assertRaises(WorkflowError) as busy:
            storage.claim_lease(conn, owner, run["run_id"], now=101.0)
        self.assertEqual(busy.exception.code, "run_busy")
        storage.claim_lease(conn, owner, run["run_id"], now=100.0 + storage.LEASE_S + 1)  # expired
        storage.release_lease(conn, owner, run["run_id"])
        storage.claim_lease(conn, owner, run["run_id"], now=500.0)
        other = Principal(owner_id="own_B", mode="trusted_local")
        with self.assertRaises(WorkflowError) as missing:
            storage.claim_lease(conn, other, run["run_id"], now=900.0)
        self.assertEqual(missing.exception.status_code, 404)


class HostedTest(ActionApiFixture, unittest.TestCase):
    def test_hosted_deployment_without_checkpointer_is_unavailable(self):
        from unittest.mock import patch
        item = self.fixture._create_item()
        previous = getattr(app.state, "agent_checkpointer", _UNSET)
        if previous is not _UNSET:
            delattr(app.state, "agent_checkpointer")
        self.addCleanup(AgentApiTest._restore, "agent_checkpointer", previous)
        with patch("content_machine.agent.routes._hosted_deployment", return_value=True):
            response = self.client.post(f"/api/workflow/agent/items/{item['item_id']}/runs", json={})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["code"], "agent_unavailable_hosted")


class AdapterGuidanceTest(unittest.TestCase):
    def _snapshot(self):
        from content_machine.workflow.context import (ArtifactSnapshot, EditorialSnapshot, ItemContext)
        return EditorialSnapshot(owner_id="own", item_id="item", version_id="ver", revision=1,
                                 destination="linkedin", format="linkedin_post",
                                 context=ItemContext(notes="Saw backpressure locally.", experience=None,
                                                     interpretation=None, sources=(),
                                                     preference_snapshot_id=None),
                                 artifact=ArtifactSnapshot(segments=()), profile=None, preferences=(),
                                 title="Queues")

    def test_guidance_is_sent_as_labelled_data(self):
        import json
        from content_machine.workflow.writing_adapters import generate_proposal
        seen = {}

        class Router:
            def complete(self, models, prompt, **kwargs):
                seen["material"] = json.loads(prompt.split("\n", 1)[1])
                seen["system"] = kwargs["system"]
                return {"segments": ["A grounded post."]}

        guidance = writer_guidance(BRIEF, ["Shorter opening"])
        generate_proposal(self._snapshot(), Router(), ["writer"], guidance=guidance)
        self.assertEqual(seen["material"]["agent_guidance"], guidance)
        self.assertIn("not evidence", seen["system"])

    def test_without_guidance_prompt_is_unchanged(self):
        from content_machine.workflow.writing_adapters import generate_proposal
        seen = {}

        class Router:
            def complete(self, models, prompt, **kwargs):
                seen["prompt"], seen["system"] = prompt, kwargs["system"]
                return {"segments": ["A grounded post."]}

        generate_proposal(self._snapshot(), Router(), ["writer"])
        self.assertNotIn("agent_guidance", seen["prompt"])
        self.assertNotIn("agent_guidance", seen["system"])

    def test_plan_brief_validates_model_output(self):
        from content_machine.agent.brief import plan_brief

        class Router:
            def __init__(self, value):
                self.value = value

            def complete(self, models, prompt, **kwargs):
                self.prompt = prompt
                return self.value

        router = Router(BRIEF)
        self.assertEqual(plan_brief(self._snapshot(), router, ["writer"])["angle"], BRIEF["angle"])
        self.assertIn("Saw backpressure locally.", router.prompt)
        self.assertNotIn('"owner_id"', router.prompt)
        with self.assertRaises(BriefValidationError):
            plan_brief(self._snapshot(), Router({"angle": ""}), ["writer"])
