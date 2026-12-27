"""Agent run records, leases and the step timeline.

LangGraph's checkpointer holds the graph state for resuming. These tables hold
what a person reads: one row per run (owned, with a status) and an ordered list
of events (one per finished step, interrupt or failure). Content of record, the
drafts, versions and approvals, stays in the workflow tables.
"""
from __future__ import annotations

import json
import sqlite3
import time
import uuid

from content_machine.workflow.errors import WorkflowError
from content_machine.workflow.persistence import atomic_write
from content_machine.workflow.schemas import Principal, utc_timestamp

STATUSES = (
    "running",
    "waiting_for_input",
    "waiting_for_quota",
    "ready_for_approval",
    "failed",
    "cancelled",
)
TERMINAL = ("ready_for_approval", "failed", "cancelled")
LEASE_S = 90.0

_STATUS_CHECK = ", ".join(f"'{status}'" for status in STATUSES)
MIGRATION_STATEMENTS = (
    f"""
CREATE TABLE IF NOT EXISTS agent_runs (
  run_id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL,
  item_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ({_STATUS_CHECK})),
  options_json TEXT NOT NULL,
  attempt INTEGER NOT NULL DEFAULT 0,
  lease_until REAL,
  error_json TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
)
""",
    "CREATE INDEX IF NOT EXISTS agent_runs_owner_item ON agent_runs (owner_id, item_id, created_at)",
    """
CREATE TABLE IF NOT EXISTS agent_events (
  run_id TEXT NOT NULL,
  seq INTEGER NOT NULL,
  node TEXT NOT NULL,
  kind TEXT NOT NULL,
  data_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (run_id, seq)
)
""",
)


def migrate_agent(conn: sqlite3.Connection) -> None:
    if getattr(conn, "dialect", None) == "postgresql":
        return  # installed by the operator, see agent/hosted.py
    with atomic_write(conn):
        for statement in MIGRATION_STATEMENTS:
            conn.execute(statement)


def _row_to_run(row) -> dict:
    keys = ("run_id", "owner_id", "item_id", "status", "options_json", "attempt",
            "lease_until", "error_json", "created_at", "updated_at")
    data = dict(zip(keys, tuple(row)))
    data["options"] = json.loads(data.pop("options_json"))
    raw_error = data.pop("error_json")
    data["error"] = json.loads(raw_error) if raw_error else None
    data.pop("lease_until")
    return data


_SELECT = ("SELECT run_id, owner_id, item_id, status, options_json, attempt, lease_until,"
           " error_json, created_at, updated_at FROM agent_runs")


def runs_since(conn: sqlite3.Connection, since: str) -> int:
    """Runs started by anyone since an ISO time or date (the site-wide limit)."""
    migrate_agent(conn)
    return int(conn.execute("SELECT COUNT(*) FROM agent_runs WHERE created_at >= ?", (since,)).fetchone()[0])


def expired_runs(conn: sqlite3.Connection, cutoff: str, limit: int) -> list[str]:
    rows = conn.execute("SELECT run_id FROM agent_runs WHERE updated_at < ? ORDER BY updated_at LIMIT ?",
                        (cutoff, limit)).fetchall()
    return [row[0] for row in rows]


def delete_run(conn: sqlite3.Connection, run_id: str) -> None:
    with atomic_write(conn):
        conn.execute("DELETE FROM agent_events WHERE run_id=?", (run_id,))
        conn.execute("DELETE FROM agent_runs WHERE run_id=?", (run_id,))


def create_run(conn: sqlite3.Connection, principal: Principal, item_id: str, options: dict,
               *, daily_limit: int | None = None) -> dict:
    """Record a new run. ``daily_limit`` caps the whole site per UTC day, counted in the
    same serialized write as the insert so simultaneous starts cannot pass it."""
    migrate_agent(conn)
    run_id = f"run_{uuid.uuid4().hex}"
    now = utc_timestamp()
    with atomic_write(conn):
        if daily_limit is not None and runs_since(conn, now[:10]) >= daily_limit:
            raise WorkflowError(429, "agent_daily_limit",
                                "Today's shared agent runs are used up. They reset at midnight UTC. "
                                "You can still create a draft suggestion or write your own.")
        conn.execute(
            "INSERT INTO agent_runs (run_id, owner_id, item_id, status, options_json, attempt,"
            " lease_until, error_json, created_at, updated_at)"
            " VALUES (?, ?, ?, 'running', ?, 0, NULL, NULL, ?, ?)",
            (run_id, principal.owner_id, item_id, json.dumps(options, sort_keys=True), now, now),
        )
    return get_run(conn, principal, run_id)


def get_run(conn: sqlite3.Connection, principal: Principal, run_id: str) -> dict:
    migrate_agent(conn)
    row = conn.execute(_SELECT + " WHERE run_id=? AND owner_id=?",
                       (run_id, principal.owner_id)).fetchone()
    if row is None:
        raise WorkflowError(404, "run_not_found", "Agent run not found")
    return _row_to_run(row)


def list_runs(conn: sqlite3.Connection, principal: Principal, item_id: str) -> list[dict]:
    migrate_agent(conn)
    rows = conn.execute(_SELECT + " WHERE owner_id=? AND item_id=? ORDER BY created_at DESC LIMIT 50",
                        (principal.owner_id, item_id)).fetchall()
    return [_row_to_run(row) for row in rows]


def claim_lease(conn: sqlite3.Connection, principal: Principal, run_id: str,
                *, now: float | None = None, lease_s: float = LEASE_S) -> None:
    """Take the run's lease or raise 409, so two requests never run one step twice."""
    now = time.time() if now is None else now
    with atomic_write(conn):
        cursor = conn.execute(
            "UPDATE agent_runs SET lease_until=? WHERE run_id=? AND owner_id=?"
            " AND (lease_until IS NULL OR lease_until < ?)",
            (now + lease_s, run_id, principal.owner_id, now),
        )
        if cursor.rowcount != 1:
            get_run(conn, principal, run_id)  # 404 when not owned
            raise WorkflowError(409, "run_busy", "This agent run is already advancing. Try again shortly.")


def release_lease(conn: sqlite3.Connection, principal: Principal, run_id: str) -> None:
    with atomic_write(conn):
        conn.execute("UPDATE agent_runs SET lease_until=NULL WHERE run_id=? AND owner_id=?",
                     (run_id, principal.owner_id))


def set_status(conn: sqlite3.Connection, principal: Principal, run_id: str, status: str,
               *, error: dict | None = None, bump_attempt: bool = False) -> None:
    if status not in STATUSES:
        raise ValueError(f"unknown agent run status {status!r}")
    with atomic_write(conn):
        conn.execute(
            "UPDATE agent_runs SET status=?, error_json=?, updated_at=?,"
            " attempt=attempt + ? WHERE run_id=? AND owner_id=?",
            (status, json.dumps(error, sort_keys=True) if error else None, utc_timestamp(),
             1 if bump_attempt else 0, run_id, principal.owner_id),
        )


def append_event(conn: sqlite3.Connection, principal: Principal, run_id: str,
                 node: str, kind: str, data: dict) -> None:
    # Ownership is checked by the caller holding the lease; events carry no owner
    # column because they are only ever read through an owned run.
    with atomic_write(conn):
        row = conn.execute("SELECT COALESCE(MAX(seq), 0) FROM agent_events WHERE run_id=?",
                           (run_id,)).fetchone()
        conn.execute(
            "INSERT INTO agent_events (run_id, seq, node, kind, data_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, int(row[0]) + 1, node, kind,
             json.dumps(data, ensure_ascii=False, sort_keys=True, default=str), utc_timestamp()),
        )


def list_events(conn: sqlite3.Connection, principal: Principal, run_id: str) -> list[dict]:
    get_run(conn, principal, run_id)
    rows = conn.execute(
        "SELECT seq, node, kind, data_json, created_at FROM agent_events WHERE run_id=? ORDER BY seq",
        (run_id,),
    ).fetchall()
    return [{"seq": r[0], "node": r[1], "kind": r[2], "data": json.loads(r[3]), "created_at": r[4]}
            for r in rows]
