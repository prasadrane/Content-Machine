"""Agent runs on the hosted site: Postgres storage and the shared daily limit.

Everything lives in its own ``agent`` schema, so the foundation migration and
its drift check stay untouched. An operator installs it once with
``tools/hosted_agent_migrate.py``; requests never create tables.

The free AI quota is shared by every visitor, so runs are limited for the site
as a whole (``CONTENT_MACHINE_AGENT_DAILY_RUNS``), not per visitor.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

from content_machine.agent import storage
from content_machine.workflow.errors import WorkflowError

logger = logging.getLogger(__name__)

SCHEMA = "agent"
SESSION_SEARCH_PATH = f"public,{SCHEMA},pg_catalog"
DEFAULT_DAILY_RUNS = 3
KEEP_DAYS = 7
PURGE_BATCH = 20
# At most 21 model calls: 1 plan, 4 claims x 2, 2 drafts x (1 draft + 4 judges + 1 grounding).
MAX_CLAIMS = 4
MAX_REVISIONS = 1
# Claims need support, so a few words of notes can only produce a one-line post.
# The browser shows the same number (AgentPanel.jsx).
MIN_MATERIAL_WORDS = 40
# One step at a time: a Council review alone fills the four free concurrent calls.
CONCURRENCY = 1

# REAL is 4 bytes in Postgres and would round the lease clock by about a minute.
_DDL = tuple(statement.replace("lease_until REAL", "lease_until DOUBLE PRECISION")
             for statement in storage.MIGRATION_STATEMENTS)
_TABLES = {"agent_runs", "agent_events", "checkpoints", "checkpoint_blobs", "checkpoint_writes",
           "checkpoint_migrations"}


def enabled(values=None) -> bool:
    """Off until the operator has installed the tables and set the switch."""
    return ((os.environ if values is None else values).get("CONTENT_MACHINE_AGENT_HOSTED") or "").strip() == "1"


def daily_runs() -> int:
    raw = os.environ.get("CONTENT_MACHINE_AGENT_DAILY_RUNS")
    if raw is None or not raw.strip():
        return DEFAULT_DAILY_RUNS
    try:
        return max(0, int(raw))
    except ValueError:
        return 0  # a typo must not open the shared quota


def material_words(context) -> int:
    """Words the agent may draw on: notes, experience, interpretation and source excerpts."""
    parts = [context.notes, context.experience, context.interpretation, *(s.excerpt for s in context.sources)]
    return sum(len((part or "").split()) for part in parts)


def require_material(context) -> None:
    if material_words(context) < MIN_MATERIAL_WORDS:
        raise WorkflowError(422, "agent_material_thin",
                            f"Add more detail first: at least {MIN_MATERIAL_WORDS} words of notes, experience "
                            "or sources. The agent only writes what they support.")


def trim_options(options: dict) -> dict:
    return {**options, "max_claims": MAX_CLAIMS,
            "max_revisions": min(int(options["max_revisions"]), MAX_REVISIONS)}


def open_checkpointer(connect):
    """A request-scoped Postgres saver. The caller closes ``saver.conn``."""
    from langgraph.checkpoint.postgres import PostgresSaver
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
    from psycopg.rows import dict_row

    conn = connect(row_factory=dict_row, prepare_threshold=None,
                   options=f"-c search_path={SCHEMA} -c statement_timeout=30000 -c lock_timeout=10000")
    # State is plain data: refuse to rebuild any other Python type from storage.
    return PostgresSaver(conn, serde=JsonPlusSerializer(allowed_msgpack_modules=None))


def purge_expired(conn, checkpointer) -> None:
    """Delete runs untouched for KEEP_DAYS with their saved progress. Drafts are kept."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    try:
        for run_id in storage.expired_runs(conn, cutoff, PURGE_BATCH):
            checkpointer.delete_thread(run_id)
            storage.delete_run(conn, run_id)
    except Exception:  # noqa: BLE001 - housekeeping must not block a new run
        logger.exception("agent run cleanup failed")


def installed(conn) -> bool:
    rows = conn.execute("SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname=%s", (SCHEMA,)).fetchall()
    return _TABLES <= {row[0] for row in rows}


def install(conn) -> None:
    """Create the private schema and tables. Safe to repeat; never drops or alters data."""
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row

    previous = conn.execute("SELECT current_setting('search_path')").fetchone()[0]
    factory = conn.row_factory
    conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    conn.execute(f"REVOKE ALL ON SCHEMA {SCHEMA} FROM PUBLIC, anon, authenticated")
    try:
        conn.execute(f"SET search_path TO {SCHEMA}")
        for statement in _DDL:
            conn.execute(statement)
        # The library builds its indexes concurrently, which needs autocommit.
        conn.row_factory = dict_row
        PostgresSaver(conn).setup()
    finally:
        conn.row_factory = factory
        conn.execute("SELECT set_config('search_path', %s, false)", (previous,))
