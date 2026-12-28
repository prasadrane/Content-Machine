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


class AgentFixture(ActionApiFixture):
    """Injected fake planner, researcher, grounder, writer and reviewer."""
    def setUp(self):
        super().setUp()
        for name in ("agent_planner", "agent_researcher", "agent_grounder", "workflow_generator",
                     "workflow_reviewer", "agent_checkpointer"):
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

        self.researched = []
        self.ground_reports = []

        def researcher(payload, **kwargs):
            claim = payload["claim"]
            self.researched.append(claim["text"])
            ids = [p["id"] for p in payload["passages"]]
            if claim["support"] == "missing":
                return {"claim": claim["text"], "expected": "missing", "status": "unsupported",
                        "evidence": None, "reason": "nothing matched", "trace": [{"tool": "search_material"}]}
            return {"claim": claim["text"], "expected": claim["support"], "status": "supported",
                    "evidence": {"passage_id": ids[0], "kind": "notes", "label": "Your notes",
                                 "quote": "Observed backpressure in a local experiment."},
                    "reason": None, "trace": [{"tool": "search_material"}, {"model": "answer"}]}

        def grounder(payload, **kwargs):
            if self.ground_reports:
                return self.ground_reports.pop(0)
            return {"claims": [], "unsupported": [], "grounded_rate": 1.0}

        app.state.agent_planner = planner
        app.state.agent_researcher = researcher
        app.state.agent_grounder = grounder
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


class AgentApiTest(AgentFixture, unittest.TestCase):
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
        # Two researchers ran in parallel; one claim had no support, so it asks you.
        self.assertEqual(sorted(self.researched), sorted(c["text"] for c in BRIEF["claims"]))
        self.assertEqual(view["run"]["status"], "waiting_for_input")
        self.assertEqual(view["pending_input"]["kind"], "author_questions")
        self.assertEqual([q["claim"] for q in view["pending_input"]["questions"]], ["We cut p99 by 40%"])
        wrong = self.client.post(f"/api/workflow/agent/runs/{run_id}/resume", json={"action": "approve"})
        self.assertEqual(wrong.status_code, 422, wrong.text)
        self.assertEqual(self.guidance, [])

        resumed = self.client.post(f"/api/workflow/agent/runs/{run_id}/resume", json={
            "action": "answer", "answers": {"0": "My load test dropped p99 from 500ms to 300ms."},
            "max_steps": 20})
        self.assertEqual(resumed.status_code, 200, resumed.text)
        view = resumed.json()
        self.assertEqual(view["run"]["status"], "ready_for_approval")
        self.assertEqual(view["composites"], [7.0, 9.4])
        self.assertEqual(view["outcome"]["reason"], "passed_gate")
        self.assertEqual(view["outcome"]["grounded_rate"], 1.0)
        nodes = [e["node"] for e in view["events"] if e["kind"] == "step"]
        self.assertEqual(nodes[:4], ["plan", "brief_gate", "research_claim", "research_claim"])
        self.assertEqual(nodes[4:6], ["author_gate", "draft"])
        self.assertEqual(sorted(nodes[6:8]), ["ground", "review"])  # parallel critics
        self.assertEqual(nodes[8:], ["route", "draft", *sorted(nodes[10:12]), "route", "finish"])
        # Draft 1 got the brief and verified evidence, including your answer;
        # draft 2 also got the council's notes.
        quotes = [e["quote"] for e in self.guidance[0]["evidence"]]
        self.assertIn("My load test dropped p99 from 500ms to 300ms.", quotes)
        self.assertEqual(self.guidance[0]["brief"]["do_not_state_as_fact"], [])
        self.assertNotIn("revision_requests", self.guidance[0])
        self.assertEqual(self.guidance[1]["revision_requests"], ["Tighten the opening"])
        item = self._item(self.item_id)
        self.assertEqual(item["artifact"]["segments"], [self.drafts[1]])
        self.assertIsNone(item["active_approval_id"])  # the agent never approves
        # Finished runs are inert.
        self.assertEqual(self.advance(run_id)["run"]["status"], "ready_for_approval")

    def test_auto_approve_brief_runs_straight_through(self):
        self.scores = [9.5]
        run_id = self.start(auto_approve_brief=True, ask_author=False)
        view = self.advance(run_id, steps=20)
        self.assertEqual(view["run"]["status"], "ready_for_approval", (view["run"]["error"], view["events"][-3:]))
        self.assertEqual(len(self.guidance), 1)

    def test_edited_brief_is_validated_and_used(self):
        self.scores = [9.5]
        run_id = self.start(ask_author=False)
        self.advance(run_id, steps=2)
        bad = self.client.post(f"/api/workflow/agent/runs/{run_id}/resume",
                               json={"action": "edit", "brief": {"angle": "x"}})
        self.assertEqual(bad.status_code, 422, bad.text)
        edited = {**BRIEF, "angle": "Queues are a product decision"}
        view = self.client.post(f"/api/workflow/agent/runs/{run_id}/resume",
                                json={"action": "edit", "brief": edited, "max_steps": 20}).json()
        self.assertEqual(view["run"]["status"], "ready_for_approval", view["run"]["error"])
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
        run_id = self.start(auto_approve_brief=True, ask_author=False)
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
        run_id = self.start(auto_approve_brief=True, ask_author=False)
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
        self.addCleanup(AgentFixture._restore, "agent_checkpointer", previous)
        with patch("content_machine.agent.routes._hosted_deployment", return_value=True):
            path = f"/api/workflow/agent/items/{item['item_id']}/runs"
            # Hosted storage has no agent tables, so neither call may touch them.
            with patch("content_machine.agent.storage.migrate_agent", side_effect=AssertionError):
                responses = [self.client.post(path, json={}), self.client.get(path)]
        for response in responses:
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


class GroundedRevisionTest(AgentFixture, unittest.TestCase):

    def test_unsupported_draft_claim_forces_a_revision_even_when_scores_pass(self):
        self.scores = [9.5, 9.5]
        self.ground_reports = [
            {"claims": [{"text": "Queues cut costs by 80%", "evidence_ids": [], "supported": False}],
             "unsupported": ["Queues cut costs by 80%"], "grounded_rate": 0.0},
            {"claims": [], "unsupported": [], "grounded_rate": 1.0},
        ]
        run_id = self.start(auto_approve_brief=True, ask_author=False)
        view = self.advance(run_id, steps=20)
        self.assertEqual(view["run"]["status"], "ready_for_approval", view["run"]["error"])
        self.assertEqual(len(self.guidance), 2)
        self.assertIn("Remove this claim or tie it to the supplied evidence: Queues cut costs by 80%",
                      self.guidance[1]["revision_requests"])
        # Without your answer the unsupported brief claim stays off-limits.
        self.assertEqual(self.guidance[0]["brief"]["do_not_state_as_fact"], ["We cut p99 by 40%"])

    def test_skipping_author_questions_drops_the_claim(self):
        self.scores = [9.5]
        run_id = self.start(auto_approve_brief=True)
        view = self.advance(run_id, steps=20)
        self.assertEqual(view["pending_input"]["kind"], "author_questions")
        view = self.client.post(f"/api/workflow/agent/runs/{run_id}/resume",
                                json={"action": "skip", "max_steps": 20}).json()
        self.assertEqual(view["run"]["status"], "ready_for_approval", view["run"]["error"])
        self.assertEqual(self.guidance[0]["brief"]["do_not_state_as_fact"], ["We cut p99 by 40%"])

    def test_missing_grounder_skips_the_check_without_failing(self):
        app.state.agent_grounder = None
        self.scores = [9.5]
        run_id = self.start(auto_approve_brief=True, ask_author=False)
        view = self.advance(run_id, steps=20)
        self.assertEqual(view["run"]["status"], "ready_for_approval", view["run"]["error"])
        self.assertTrue(any("Grounding check unavailable" in e["data"]["summary"] for e in view["events"]))


class ResearchUnitTest(unittest.TestCase):
    passages = [
        {"id": "notes:1", "kind": "notes", "label": "Your notes",
         "text": "We moved the ingest queue to a bounded buffer of 500 items. Latency rose slightly."},
        {"id": "src-a:1", "kind": "source", "label": "Queue article",
         "text": "A bounded queue applies backpressure to producers when it is full."},
    ]

    class Router:
        def __init__(self, *steps):
            self.steps = list(steps)
            self.prompts = []

        def complete(self, models, prompt, **kwargs):
            self.prompts.append(prompt)
            return self.steps.pop(0)

    def test_search_ranks_relevant_passage_first(self):
        from content_machine.agent.material import search
        self.assertEqual(search(self.passages, "bounded queue backpressure")[0]["id"], "src-a:1")
        self.assertEqual(search(self.passages, "the of and"), [])

    def test_verbatim_quote_is_supported(self):
        from content_machine.agent.research import research_claim
        router = self.Router({"action": "answer", "passage_id": "src-a:1",
                              "quote": "A bounded queue applies backpressure to producers"})
        result = research_claim({"text": "Bounded queues apply backpressure", "support": "source"},
                                self.passages, router, ["fast"])
        self.assertEqual(result["status"], "supported")
        self.assertEqual(result["evidence"]["passage_id"], "src-a:1")

    def test_paraphrased_quote_is_rejected(self):
        from content_machine.agent.research import research_claim
        router = self.Router({"action": "answer", "passage_id": "src-a:1",
                              "quote": "Bounded queues push back on producers when full"})
        result = research_claim({"text": "Bounded queues apply backpressure", "support": "source"},
                                self.passages, router, ["fast"])
        self.assertEqual(result["status"], "unsupported")
        self.assertIn({"check": "quote_not_verbatim"}, result["trace"])

    def test_second_search_then_answer_within_budget(self):
        from content_machine.agent.research import research_claim
        router = self.Router({"action": "search", "query": "ingest buffer 500 items"},
                             {"action": "answer", "passage_id": "notes:1",
                              "quote": "We moved the ingest queue to a bounded buffer of 500 items."})
        result = research_claim({"text": "The ingest queue holds 500 items", "support": "notes"},
                                self.passages, router, ["fast"])
        self.assertEqual(result["status"], "supported")
        self.assertEqual([t.get("tool") for t in result["trace"] if "tool" in t],
                         ["search_material", "search_material"])

    def test_budget_exhausted_is_unsupported_and_model_never_called_without_hits(self):
        from content_machine.agent.research import research_claim
        router = self.Router({"action": "search", "query": "backpressure"}, {"action": "search", "query": "x"})
        result = research_claim({"text": "bounded queue", "support": "source"}, self.passages, router, ["fast"])
        self.assertEqual(result["status"], "unsupported")
        empty = self.Router()
        result = research_claim({"text": "kubernetes autoscaling", "support": "missing"},
                                self.passages, empty, ["fast"])
        self.assertEqual((result["status"], empty.prompts), ("unsupported", []))

    def test_quote_must_be_long_enough(self):
        from content_machine.agent.material import quote_in
        self.assertFalse(quote_in("A bounded queue applies backpressure.", "queue"))
        self.assertTrue(quote_in("A bounded  queue\napplies backpressure.", "a bounded queue applies"))


class GroundingUnitTest(unittest.TestCase):
    def test_only_known_evidence_ids_count(self):
        from content_machine.agent.grounding import score_report
        pack = [{"id": "E1", "claim": "c", "quote": "q", "kind": "notes"}]
        report = score_report({"claims": [{"text": "a", "evidence_ids": ["E1"]},
                                          {"text": "b", "evidence_ids": ["E9"]}]}, pack)
        self.assertEqual(report["unsupported"], ["b"])
        self.assertEqual(report["grounded_rate"], 0.5)
        self.assertEqual(score_report({"claims": []}, pack)["grounded_rate"], 1.0)

    def test_evidence_pack_keeps_supported_only(self):
        from content_machine.agent.grounding import evidence_pack
        pack = evidence_pack([
            {"claim": "x", "status": "supported", "evidence": {"quote": "q1", "kind": "notes"}},
            {"claim": "y", "status": "unsupported", "evidence": None},
        ])
        self.assertEqual(pack, [{"id": "E1", "claim": "x", "quote": "q1", "kind": "notes"}])

    def test_policy_unsupported_claims_override_the_gate(self):
        self.assertEqual(decide([9.5], [], gate=9.0, revisions_done=0, unsupported=["c"]).reason,
                         "unsupported_claims")
        self.assertEqual(decide([9.5], [], gate=9.0, revisions_done=2, unsupported=["c"]).reason,
                         "max_revisions")


class BestDraftTest(AgentFixture, unittest.TestCase):
    def finish(self, scores, reports=()):
        self.scores, self.ground_reports = list(scores), list(reports)
        view = self.advance(self.start(auto_approve_brief=True, ask_author=False, max_revisions=1), 20)
        self.assertEqual(view["run"]["status"], "ready_for_approval")
        return view, self._item(self.item_id)["artifact"]["segments"][0]

    @staticmethod
    def report(*unsupported):
        return {"claims": [], "unsupported": list(unsupported), "grounded_rate": 0.5 if unsupported else 1.0}

    def test_a_worse_revision_is_replaced_by_the_better_earlier_draft(self):
        view, saved = self.finish([7.0, 5.0])
        self.assertEqual(saved, self.drafts[0])
        self.assertEqual((view["outcome"]["kept_draft"], view["outcome"]["composite"]), (1, 7.0))
        self.assertTrue(view["events"][-1]["data"]["restored"])
        self.assertIn("draft 2 scored lower", view["events"][-1]["data"]["summary"])

    def test_a_better_revision_is_kept(self):
        view, saved = self.finish([5.0, 7.0])
        self.assertEqual((saved, view["outcome"]["kept_draft"]), (self.drafts[1], 2))
        self.assertFalse(view["events"][-1]["data"]["restored"])

    def test_an_unsupported_claim_loses_to_a_grounded_draft_with_a_lower_score(self):
        view, saved = self.finish([8.0, 5.0], [self.report("Made up"), self.report()])
        self.assertEqual((saved, view["outcome"]["unsupported_claims"]), (self.drafts[1], []))

    def test_the_kept_drafts_own_unsupported_claims_are_reported(self):
        view, saved = self.finish([7.0, 8.0], [self.report("One"), self.report("One", "Two")])
        self.assertEqual((saved, view["outcome"]["unsupported_claims"]), (self.drafts[0], ["One"]))
        self.assertIn("draft 2 had more claims without evidence", view["events"][-1]["data"]["summary"])

    def test_an_edit_you_made_during_the_run_is_never_overwritten(self):
        self.scores = [7.0, 5.0]
        run_id = self.start(auto_approve_brief=True, ask_author=False, max_revisions=1)
        while self.advance(run_id)["next"] != ["finish"]:
            pass
        item = self._item(self.item_id)
        mine = {"expected_revision": item["working_revision"], "artifact": {"segments": ["My own words."]}}
        self.assertEqual(self.fixture._patch(self.item_id, mine).status_code, 200)
        self.assertEqual(self.advance(run_id)["run"]["status"], "ready_for_approval")
        self.assertEqual(self._item(self.item_id)["artifact"]["segments"], ["My own words."])
