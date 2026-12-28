"""Hosted agent runs: site-wide limit, trimmed cost, and the journey on real Postgres.

The Postgres classes need a disposable server and are skipped without one:
CONTENT_MACHINE_TEST_POSTGRES_URL=postgresql://postgres:pw@127.0.0.1:5432/postgres
Never point it at a shared database: the tests drop and recreate the schemas.
"""
import os
import time
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import test_agent as base
from content_machine.agent import hosted, storage
from content_machine.api.app import app
from content_machine.workflow.errors import WorkflowError
from content_machine.workflow.schemas import Principal
from workflow_action_fixtures import ActionApiFixture

ROOT = Path(__file__).resolve().parents[1]
PG_URL = os.environ.get("CONTENT_MACHINE_TEST_POSTGRES_URL", "")


class HostedAgentFixture(base.AgentFixture):
    """The agent fixture as the hosted site runs it (SQLite and an in-memory saver)."""

    def setUp(self):
        super().setUp()
        hosted_mode = patch("content_machine.agent.routes._hosted_deployment", return_value=True)
        hosted_mode.start()
        self.addCleanup(hosted_mode.stop)
        enough = patch.object(hosted, "MIN_MATERIAL_WORDS", 1)
        enough.start()
        self.addCleanup(enough.stop)

    def post_run(self, **options):
        return self.client.post(f"/api/workflow/agent/items/{self.item_id}/runs", json=options)


class HostedLimitsTest(HostedAgentFixture, unittest.TestCase):
    def test_daily_limit_is_shared_by_the_site_not_set_per_visitor(self):
        for _ in range(hosted.DEFAULT_DAILY_RUNS):  # one visitor may use them all
            self.assertEqual(self.post_run().status_code, 201)
        status = self.client.get("/api/workflow/agent/status").json()
        self.assertEqual(status, {"available": True, "daily_runs": 3, "runs_left": 0})
        refused = self.post_run()
        self.assertEqual((refused.status_code, refused.json()["code"]), (429, "agent_daily_limit"))

    def test_yesterdays_runs_do_not_count(self):
        for _ in range(3):
            self.post_run()
        conn = app.state.workflow_connection_factory()
        conn.execute("UPDATE agent_runs SET created_at='2020-01-01T23:59:59.999Z'")
        conn.commit()
        self.assertEqual(self.client.get("/api/workflow/agent/status").json()["runs_left"], 3)
        self.assertEqual(self.post_run().status_code, 201)

    def test_limit_is_configurable_and_invalid_values_close_it(self):
        for raw, expected in (("7", 7), ("0", 0), ("many", 0), ("-2", 0)):
            with self.subTest(raw=raw), patch.dict(os.environ, {"CONTENT_MACHINE_AGENT_DAILY_RUNS": raw}):
                self.assertEqual(hosted.daily_runs(), expected)

    def test_hosted_runs_are_trimmed_and_the_browser_cannot_raise_them(self):
        options = self.post_run(max_revisions=3).json()["run"]["options"]
        self.assertEqual((options["max_revisions"], options["max_claims"]), (1, 4))
        self.assertEqual(self.post_run(max_claims=9).status_code, 422)

    def test_only_the_allowed_number_of_claims_is_researched_and_the_rest_stay_off_limits(self):
        claims = [{"text": f"Claim {n}", "support": "source"} for n in range(6)]
        app.state.agent_planner = lambda snapshot, **kwargs: {**base.BRIEF, "claims": claims}
        run_id = self.start(auto_approve_brief=True, ask_author=False)
        self.advance(run_id, 20)
        self.assertEqual(len(self.researched), 4)
        self.assertEqual(self.guidance[0]["brief"]["do_not_state_as_fact"], ["Claim 4", "Claim 5"])

    def test_steps_run_one_at_a_time_so_calls_fit_the_free_concurrency(self):
        active, peak = [], []
        original = app.state.agent_researcher

        def researcher(payload, **kwargs):
            active.append(1)
            peak.append(len(active))
            time.sleep(0.02)
            active.pop()
            return original(payload, **kwargs)
        app.state.agent_researcher = researcher
        self.advance(self.start(auto_approve_brief=True, ask_author=False), 20)
        self.assertEqual(max(peak), 1)


class ThinMaterialTest(HostedAgentFixture, unittest.TestCase):
    def test_thin_notes_are_refused_before_a_shared_run_is_used(self):
        with patch.object(hosted, "MIN_MATERIAL_WORDS", 40):
            refused = self.post_run()
        self.assertEqual((refused.status_code, refused.json()["code"]), (422, "agent_material_thin"))
        self.assertEqual(self.client.get("/api/workflow/agent/status").json()["runs_left"], 3)

    def test_every_kind_of_material_counts(self):
        from content_machine.workflow.schemas import Context
        context = Context(notes="one two", experience="three", interpretation="four", sources=[{
            "source_id": "s", "url": "https://example.com/a", "title": "t", "excerpt": "five six",
            "fetched_at": "2026-01-01T00:00:00.000Z"}])
        self.assertEqual(hosted.material_words(context), 6)

    def test_the_starter_examples_have_enough_to_work_with(self):
        from content_machine.workflow.guests import _EXAMPLES
        from content_machine.workflow.schemas import Context
        for example in _EXAMPLES:
            self.assertGreaterEqual(hosted.material_words(Context(notes=example["notes"])), 80, example["key"])


class LocalLimitsTest(base.AgentFixture, unittest.TestCase):
    def test_local_runs_are_unlimited_and_keep_the_full_options(self):
        for _ in range(5):
            self.start(max_revisions=3)
        self.assertEqual(self.client.get("/api/workflow/agent/status").json(),
                         {"available": True, "daily_runs": None, "runs_left": None})


class HostedSwitchTest(ActionApiFixture, unittest.TestCase):
    def test_status_says_unavailable_without_touching_agent_tables(self):
        with patch("content_machine.agent.routes._hosted_deployment", return_value=True), \
                patch("content_machine.agent.storage.migrate_agent", side_effect=AssertionError):
            response = self.client.get("/api/workflow/agent/status")
        self.assertEqual((response.status_code, response.json()["available"]), (200, False))

    def test_agent_is_off_unless_the_operator_turns_it_on(self):
        for value, expected in ((None, False), ("0", False), ("yes", False), ("1", True)):
            env = {} if value is None else {"CONTENT_MACHINE_AGENT_HOSTED": value}
            self.assertEqual(hosted.enabled(env), expected)


class ReviewWithoutWordingTest(unittest.TestCase):
    def test_agent_review_skips_the_wording_call(self):
        from content_machine.workflow import runtime
        with patch.object(runtime, "_router_and_config", return_value=(object(), None)), \
                patch.object(runtime, "review_snapshot", return_value={"proposals": []}), \
                patch.object(runtime, "validate_review_advice", side_effect=lambda advice, snapshot: advice), \
                patch.object(runtime, "suggest_wording", side_effect=AssertionError("wasted call")):
            self.assertEqual(runtime.review_scores(object()), {"proposals": []})
        self.assertIs(runtime.AGENT_REVIEW.get(runtime.review), runtime.review_scores)


class PostgresSwap(ActionApiFixture):
    """Point the shared API fixture at a fresh hosted schema on a disposable server."""

    def setUp(self):
        super().setUp()
        import psycopg
        from tools import hosted_migrate
        self.admin = psycopg.connect(PG_URL, autocommit=True)
        self.addCleanup(self.admin.close)
        self.admin.execute("DROP SCHEMA IF EXISTS public CASCADE; DROP SCHEMA IF EXISTS agent CASCADE;"
                           " CREATE SCHEMA public")
        self.admin.execute(hosted_migrate.NEON_PRELUDE_PATH.read_text(encoding="utf-8"))
        self.admin.execute(hosted_migrate.SQL_PATH.read_text(encoding="utf-8"))
        hosted.install(self.admin)
        self.fixture.a = Principal(owner_id=str(uuid.uuid4()), mode="hosted_verified")
        self.fixture.b = Principal(owner_id=str(uuid.uuid4()), mode="hosted_verified")
        self.fixture._as(self.fixture.a)

        def connect():
            from content_machine.workflow.postgres_session import PostgresSession
            return PostgresSession(psycopg.connect(PG_URL, autocommit=True, prepare_threshold=None,
                                                   options=f"-c search_path={hosted.SESSION_SEARCH_PATH}"))
        app.state.workflow_connection_factory = connect


@unittest.skipUnless(PG_URL, "set CONTENT_MACHINE_TEST_POSTGRES_URL to a disposable server")
class PostgresAgentTest(base.AgentApiTest, PostgresSwap):
    """Every local agent journey again, on Postgres, with a new saver per request."""

    def setUp(self):
        super().setUp()
        import psycopg
        delattr(app.state, "agent_checkpointer")
        self.addCleanup(base.AgentFixture._restore, "agent_checkpointer_factory",
                        getattr(app.state, "agent_checkpointer_factory", base._UNSET))
        self.savers = []

        def factory():
            saver = hosted.open_checkpointer(lambda **options: psycopg.connect(PG_URL, autocommit=True, **options))
            self.savers.append(saver)
            return saver
        app.state.agent_checkpointer_factory = factory
        hosted_mode = patch("content_machine.agent.routes._hosted_deployment", return_value=True)
        hosted_mode.start()
        self.addCleanup(hosted_mode.stop)
        enough = patch.object(hosted, "MIN_MATERIAL_WORDS", 1)
        enough.start()
        self.addCleanup(enough.stop)

    def test_every_request_closes_its_checkpoint_connection(self):
        self.advance(self.start())
        self.assertGreaterEqual(len(self.savers), 2)
        self.assertTrue(all(saver.conn.closed for saver in self.savers))

    def test_lease_keeps_sub_second_precision(self):
        run_id = self.start()
        conn = app.state.workflow_connection_factory()
        self.addCleanup(conn.close)
        now = 1798406660.25
        storage.claim_lease(conn, self.fixture.a, run_id, now=now)
        with self.assertRaises(WorkflowError) as busy:
            storage.claim_lease(conn, self.fixture.a, run_id, now=now + storage.LEASE_S - 1)
        self.assertEqual(busy.exception.code, "run_busy")
        storage.claim_lease(conn, self.fixture.a, run_id, now=now + storage.LEASE_S + 1)

    def test_visitors_cannot_list_resume_or_cancel_each_others_runs(self):
        run_id = self.start()
        self.advance(run_id)
        self.fixture._as(self.fixture.b)
        for path, body in (("resume", {"action": "approve"}), ("cancel", {}), ("advance", {})):
            response = self.client.post(f"/api/workflow/agent/runs/{run_id}/{path}", json=body)
            self.assertEqual(response.status_code, 404, path)
        self.assertEqual(self.client.get(f"/api/workflow/agent/items/{self.item_id}/runs").status_code, 404)

    def test_expired_runs_and_their_saved_progress_are_deleted(self):
        old = self.start()
        self.advance(old)
        stamp = (datetime.now(timezone.utc) - timedelta(days=hosted.KEEP_DAYS + 1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        self.admin.execute("UPDATE agent.agent_runs SET updated_at=%s", (stamp,))
        new = self.start()
        for table, column in (("agent_runs", "run_id"), ("agent_events", "run_id"), ("checkpoints", "thread_id"),
                              ("checkpoint_writes", "thread_id"), ("checkpoint_blobs", "thread_id")):
            count = self.admin.execute(f"SELECT count(*) FROM agent.{table} WHERE {column}=%s", (old,)).fetchone()[0]
            self.assertEqual(count, 0, table)
        self.assertEqual(self.client.get(f"/api/workflow/agent/runs/{new}").status_code, 200)

    def test_install_is_repeatable_private_and_leaves_the_foundation_untouched(self):
        from tools import hosted_migrate
        before = hosted_migrate._inventory(self.admin, "public")
        self.start()
        hosted.install(self.admin)
        self.assertTrue(hosted.installed(self.admin))
        self.assertEqual(self.admin.execute("SELECT count(*) FROM agent.agent_runs").fetchone()[0], 1)
        self.assertEqual(hosted_migrate._inventory(self.admin, "public"), before)
        for role in ("anon", "authenticated"):
            self.assertFalse(self.admin.execute("SELECT has_schema_privilege(%s, 'agent', 'USAGE')",
                                                (role,)).fetchone()[0])


if __name__ == "__main__":
    unittest.main()
