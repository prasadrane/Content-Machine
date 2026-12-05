"""feedback_events: one row per signal, owner-scoped, append-only in practice."""
from __future__ import annotations

import json
import sqlite3
import uuid

from content_machine.workflow.errors import WorkflowError
from content_machine.workflow.persistence import atomic_write
from content_machine.workflow.schemas import Principal, utc_timestamp

SOURCES = ("rating", "manual", "screenshot", "buffer", "file", "edit", "outcome")
METRICS = (
    "rating", "impressions", "reach", "reactions", "comments", "reposts", "shares", "clicks",
    "engagement_rate", "profile_views", "followers_gained", "video_views", "edit_similarity",
    "inbound_messages",
)
_SOURCE_CHECK = ", ".join(f"'{s}'" for s in SOURCES)

MIGRATION_STATEMENTS = (
    f"""
CREATE TABLE IF NOT EXISTS feedback_events (
  event_id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL,
  item_id TEXT NOT NULL,
  version_id TEXT,
  source TEXT NOT NULL CHECK (source IN ({_SOURCE_CHECK})),
  target TEXT,
  metric TEXT NOT NULL,
  value REAL,
  note TEXT,
  confidence REAL,
  confirmed INTEGER NOT NULL DEFAULT 0,
  batch_id TEXT,
  created_at TEXT NOT NULL
)
""",
    "CREATE INDEX IF NOT EXISTS feedback_owner_item ON feedback_events (owner_id, item_id, created_at)",
    "CREATE INDEX IF NOT EXISTS feedback_batch ON feedback_events (owner_id, batch_id)",
    """
CREATE TABLE IF NOT EXISTS scheduled_posts (
  owner_id TEXT NOT NULL,
  item_id TEXT NOT NULL,
  version_id TEXT NOT NULL,
  channel_id TEXT NOT NULL,
  service TEXT NOT NULL,
  buffer_post_id TEXT NOT NULL,
  due_at TEXT,
  created_at TEXT NOT NULL,
  PRIMARY KEY (owner_id, buffer_post_id)
)
""",
)
_COLUMNS = ("event_id", "item_id", "version_id", "source", "target", "metric", "value", "note",
            "confidence", "confirmed", "batch_id", "created_at")


def migrate_feedback(conn: sqlite3.Connection) -> None:
    with atomic_write(conn):
        for statement in MIGRATION_STATEMENTS:
            conn.execute(statement)


def record(conn: sqlite3.Connection, principal: Principal, item_id: str, *, source: str, metric: str,
           value: float | None, confirmed: bool, version_id: str | None = None, target: str | None = None,
           note: str | None = None, confidence: float | None = None, batch_id: str | None = None) -> dict:
    if source not in SOURCES:
        raise WorkflowError(422, "invalid_feedback", f"Unknown feedback source {source!r}")
    if metric not in METRICS:
        raise WorkflowError(422, "invalid_feedback", f"Unknown metric {metric!r}")
    migrate_feedback(conn)
    event_id = f"fb_{uuid.uuid4().hex}"
    with atomic_write(conn):
        conn.execute(
            "INSERT INTO feedback_events (event_id, owner_id, item_id, version_id, source, target, metric,"
            " value, note, confidence, confirmed, batch_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (event_id, principal.owner_id, item_id, version_id, source, target, metric,
             None if value is None else float(value), (note or None) and note[:2000],
             confidence, 1 if confirmed else 0, batch_id, utc_timestamp()),
        )
    return get_event(conn, principal, event_id)


def _row(row) -> dict:
    data = dict(zip(_COLUMNS, tuple(row)))
    data["confirmed"] = bool(data["confirmed"])
    return data


def get_event(conn, principal: Principal, event_id: str) -> dict:
    row = conn.execute(f"SELECT {', '.join(_COLUMNS)} FROM feedback_events WHERE event_id=? AND owner_id=?",
                       (event_id, principal.owner_id)).fetchone()
    if row is None:
        raise WorkflowError(404, "feedback_not_found", "Feedback not found")
    return _row(row)


def list_events(conn, principal: Principal, item_id: str | None = None, *, confirmed_only: bool = False) -> list[dict]:
    migrate_feedback(conn)
    sql = f"SELECT {', '.join(_COLUMNS)} FROM feedback_events WHERE owner_id=?"
    params: list = [principal.owner_id]
    if item_id is not None:
        sql += " AND item_id=?"
        params.append(item_id)
    if confirmed_only:
        sql += " AND confirmed=1"
    rows = conn.execute(sql + " ORDER BY created_at, event_id", params).fetchall()
    return [_row(r) for r in rows]


def batch_events(conn, principal: Principal, batch_id: str) -> list[dict]:
    migrate_feedback(conn)
    rows = conn.execute(f"SELECT {', '.join(_COLUMNS)} FROM feedback_events WHERE owner_id=? AND batch_id=?"
                        " ORDER BY created_at, event_id", (principal.owner_id, batch_id)).fetchall()
    return [_row(r) for r in rows]


def confirm_batch(conn, principal: Principal, batch_id: str, values: dict[str, float | None]) -> list[dict]:
    """Confirm a screenshot extraction with the author's corrected values.

    Metrics set to None are deleted (the author said the reading was wrong and
    gave no value); others are updated and marked confirmed.
    """
    events = batch_events(conn, principal, batch_id)
    if not events:
        raise WorkflowError(404, "feedback_not_found", "Nothing to confirm")
    if any(e["confirmed"] for e in events):
        raise WorkflowError(409, "already_confirmed", "These results are already confirmed")
    with atomic_write(conn):
        for event in events:
            if event["metric"] not in values:
                continue
            value = values[event["metric"]]
            if value is None:
                conn.execute("DELETE FROM feedback_events WHERE event_id=? AND owner_id=?",
                             (event["event_id"], principal.owner_id))
            else:
                conn.execute("UPDATE feedback_events SET value=?, confirmed=1 WHERE event_id=? AND owner_id=?",
                             (float(value), event["event_id"], principal.owner_id))
        # Readings the author did not mention stay unconfirmed and are ignored by learning.
    return batch_events(conn, principal, batch_id)


def as_note(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True)[:2000]


def record_scheduled_post(conn, principal: Principal, item_id: str, version_id: str, *, channel_id: str,
                          service: str, buffer_post_id: str, due_at: str | None) -> None:
    migrate_feedback(conn)
    with atomic_write(conn):
        conn.execute(
            "INSERT OR IGNORE INTO scheduled_posts (owner_id, item_id, version_id, channel_id, service,"
            " buffer_post_id, due_at, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (principal.owner_id, item_id, version_id, channel_id, service, buffer_post_id, due_at,
             utc_timestamp()))


def scheduled_posts(conn, principal: Principal, item_id: str) -> list[dict]:
    migrate_feedback(conn)
    rows = conn.execute("SELECT version_id, channel_id, service, buffer_post_id, due_at FROM scheduled_posts"
                        " WHERE owner_id=? AND item_id=? ORDER BY created_at", (principal.owner_id, item_id)).fetchall()
    return [dict(zip(("version_id", "channel_id", "service", "buffer_post_id", "due_at"), tuple(r))) for r in rows]


def has_batch(conn, principal: Principal, batch_id: str) -> bool:
    migrate_feedback(conn)
    return conn.execute("SELECT 1 FROM feedback_events WHERE owner_id=? AND batch_id=? LIMIT 1",
                        (principal.owner_id, batch_id)).fetchone() is not None
