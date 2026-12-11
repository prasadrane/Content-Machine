"""LessonsStore: governed append-only lessons file (plan v2 §6).

Governance requirements (P2-F7):
1. Provenance per rule: project_id, created_at (via SQLite default).
2. Decay: status field; periodic passes flag untouched rules.
3. Conflict detection: cosine similarity against active-rule embeddings.
4. Cap/merge: hard cap (default 150) → merge_required signal.
5. Never auto-append: propose() → pending; human must call approve().

Embedding model: a deterministic feature-hashing embedder (DefaultEmbedder),
pure NumPy with no download or network call; an injected model can replace it.
Its token hash is stable across processes (hashlib, not the salted built-in
``hash()``), and conflict checks re-embed stored rule text instead of trusting
stored vectors, so results do not change after a restart.
Cosine similarity threshold: 0.8 (plan v2 §6 item 3).

Approve/reject raise ``RuleNotFound`` (LookupError), ``InvalidRuleTransition``
and ``RuleCapExceeded`` (ValueError) instead of silently doing nothing.
"""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from typing import Optional

import numpy as np


class RuleNotFound(LookupError):
    """No lesson row with the given id."""


class InvalidRuleTransition(ValueError):
    """The requested status change is not allowed from the rule's current status."""


class RuleCapExceeded(ValueError):
    """Approving would exceed the active-rule cap."""


# ---------------------------------------------------------------------------
# Result type returned by propose()
# ---------------------------------------------------------------------------

@dataclass
class ProposeResult:
    """Outcome of proposing a new lesson rule."""

    rule_id: Optional[int] = None  # DB id of the inserted row (None if blocked)
    is_conflict: bool = False       # True → similar rule exists; merge candidate
    conflict_rule_id: Optional[int] = None  # ID of the conflicting rule
    merge_required: bool = False    # True → active-rule cap reached
    inserted: bool = False          # True when row was written to DB


# ---------------------------------------------------------------------------
# Similarity helpers (no external deps beyond numpy)
# ---------------------------------------------------------------------------

def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


def _stable_bucket(word: str, dim: int) -> int:
    """Process-independent bucket. The built-in hash() is salted per process
    (PYTHONHASHSEED), which made stored vectors meaningless after a restart."""
    digest = hashlib.blake2b(word.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") % dim


class DefaultEmbedder:
    """Fast deterministic token-hash embedding (pure NumPy, zero network, zero blocking).

    Buckets come from ``_stable_bucket`` (blake2b), which is stable across
    processes, unlike the built-in ``hash``, which PYTHONHASHSEED salts.
    """
    DIM = 128

    def encode(self, text: str, normalize_embeddings: bool = True) -> np.ndarray:
        vec = np.zeros(self.DIM, dtype=np.float32)
        for word in text.lower().split():
            idx = _stable_bucket(word, self.DIM)
            vec[idx] += 1.0
        if normalize_embeddings:
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec /= norm
        return vec


def _embed(text: str, model) -> np.ndarray:
    """Embed text using the model."""
    return model.encode(text, normalize_embeddings=True)


# ---------------------------------------------------------------------------
# LessonsStore
# ---------------------------------------------------------------------------

CONFLICT_THRESHOLD = 0.80   # cosine similarity → merge candidate
DEFAULT_CAP = 150            # hard rule cap before merge pass required


class LessonsStore:
    """CRUD interface for the lessons table with governance enforced.

    Args:
        db_conn:    Open SQLite connection (with the content_machine schema).
        cap:        Hard cap on active rule count. Defaults to 150.
        embed_model: Pre-loaded model or DefaultEmbedder.
    """

    def __init__(
        self,
        db_conn: sqlite3.Connection,
        cap: int = DEFAULT_CAP,
        embed_model=None,
    ):
        self.db_conn = db_conn
        self.cap = cap
        self._embed_model = embed_model if embed_model is not None else DefaultEmbedder()

    def _model(self):
        return self._embed_model


    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _active_count(self) -> int:
        row = self.db_conn.execute(
            "SELECT COUNT(*) FROM lessons WHERE status='active'"
        ).fetchone()
        return row[0]

    def _find_conflict(self, embedding: np.ndarray) -> Optional[int]:
        """Return the id of the most similar active rule if cos >= threshold.

        Stored rule vectors are re-derived from rule text with the current
        model: rows written by an older embedder (or another process before the
        stable hash) would otherwise compare against incompatible vectors.
        """
        rows = self.db_conn.execute(
            "SELECT id, rule_text FROM lessons WHERE status='active'"
        ).fetchall()
        model = self._model()
        best_sim = 0.0
        best_id = None
        for row in rows:
            stored = _embed(row["rule_text"], model)
            sim = _cosine(embedding, stored)
            if sim > best_sim:
                best_sim = sim
                best_id = row["id"]
        if best_sim >= CONFLICT_THRESHOLD:
            return best_id
        return None

    def _find_conflict_text(self, rule_text: str) -> Optional[int]:
        """Fast token-based similarity fallback when neural embeddings are unavailable."""
        rows = self.db_conn.execute(
            "SELECT id, rule_text FROM lessons WHERE status='active'"
        ).fetchall()
        words_new = set(rule_text.lower().split())
        if not words_new:
            return None
        for row in rows:
            words_existing = set(row["rule_text"].lower().split())
            if not words_existing:
                continue
            sim = len(words_new & words_existing) / len(words_new | words_existing)
            if sim >= 0.70:
                return row["id"]
        return None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def propose(self, rule: str, project_id: str) -> ProposeResult:
        """Insert a rule as status='pending' after conflict and cap checks.

        Args:
            rule:       The declarative rule text.
            project_id: Source project slug (provenance).

        Returns:
            ProposeResult with conflict/cap flags set when applicable.
            Even on conflict, the row is inserted as 'pending' so the
            operator can review and decide whether to merge.
        """
        # Hard-cap check (active rules only)
        if self._active_count() >= self.cap:
            return ProposeResult(merge_required=True)

        emb_bytes = None
        conflict_id = None

        try:
            model = self._model()
            if model is not None:
                emb = _embed(rule, model)
                emb_bytes = emb.astype(np.float32).tobytes()
                if self._active_count() > 0:
                    conflict_id = self._find_conflict(emb)
        except Exception:
            pass

        if conflict_id is None and self._active_count() > 0:
            conflict_id = self._find_conflict_text(rule)


        # Insert as pending regardless of conflict (operator decides)
        try:
            cur = self.db_conn.execute(
                """
                INSERT INTO lessons(rule_text, provenance_project, embedding, status)
                VALUES (?, ?, ?, 'pending')
                """,
                (rule, project_id, emb_bytes),
            )
        except sqlite3.IntegrityError:
            # Exact duplicate rule_text (UNIQUE): report it as a conflict with
            # the existing row instead of raising.
            self.db_conn.rollback()
            existing = self.db_conn.execute(
                "SELECT id FROM lessons WHERE rule_text=?", (rule,)
            ).fetchone()
            if existing is None:
                raise
            return ProposeResult(
                rule_id=existing["id"], is_conflict=True,
                conflict_rule_id=existing["id"], inserted=False,
            )
        self.db_conn.commit()
        rule_id = cur.lastrowid

        return ProposeResult(
            rule_id=rule_id,
            is_conflict=conflict_id is not None,
            conflict_rule_id=conflict_id,
            merge_required=False,
            inserted=True,
        )

    def _status_of(self, rule_id: int) -> str:
        row = self.db_conn.execute(
            "SELECT status FROM lessons WHERE id=?", (rule_id,)
        ).fetchone()
        if row is None:
            raise RuleNotFound(f"lesson {rule_id} not found")
        return row["status"]

    def approve(self, rule_id: int) -> None:
        """Human approval: pending -> active, atomically honouring the cap.

        Raises RuleNotFound, InvalidRuleTransition (not pending) or
        RuleCapExceeded (active count already >= cap).
        """
        cur = self.db_conn.execute(
            """
            UPDATE lessons SET status='active'
            WHERE id=? AND status='pending'
              AND (SELECT COUNT(*) FROM lessons WHERE status='active') < ?
            """,
            (rule_id, self.cap),
        )
        self.db_conn.commit()
        if cur.rowcount == 1:
            return
        status = self._status_of(rule_id)
        if status != "pending":
            raise InvalidRuleTransition(f"cannot approve a rule that is {status}")
        raise RuleCapExceeded(f"active rule cap ({self.cap}) reached; merge rules first")

    def reject(self, rule_id: int) -> None:
        """Human rejection: pending/active -> rejected.

        Raises RuleNotFound or InvalidRuleTransition (already rejected).
        """
        cur = self.db_conn.execute(
            "UPDATE lessons SET status='rejected' WHERE id=? AND status IN ('pending','active')",
            (rule_id,),
        )
        self.db_conn.commit()
        if cur.rowcount == 1:
            return
        status = self._status_of(rule_id)
        raise InvalidRuleTransition(f"cannot reject a rule that is {status}")

    def active_rules(self) -> list[sqlite3.Row]:
        """Return all active rules ordered by created_at."""
        return self.db_conn.execute(
            "SELECT * FROM lessons WHERE status='active' ORDER BY created_at"
        ).fetchall()

    def pending_rules(self) -> list[sqlite3.Row]:
        """Return all pending rules awaiting human review."""
        return self.db_conn.execute(
            "SELECT * FROM lessons WHERE status='pending' ORDER BY created_at"
        ).fetchall()
