"""Regression tests: seed sync vs runtime edits, governed-rule status, stable embeddings, rule transitions."""

from __future__ import annotations

import os
import subprocess
import sys

import numpy as np
import pytest

from content_machine.knowledge import provider
from content_machine.lessons.store import (
    DefaultEmbedder,
    InvalidRuleTransition,
    LessonsStore,
    RuleCapExceeded,
    RuleNotFound,
)
from content_machine.profile.manager import ProfileManager, UpdateProfileRequest
from content_machine.storage import paths
from content_machine.storage.db import connect


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTENT_MACHINE_HOME", str(tmp_path))
    monkeypatch.delenv("DEMO_MODE", raising=False)
    return tmp_path


# --- 1. profile edits vs seed sync -------------------------------------------

def test_profile_edit_survives_voice_guide_read(home):
    mgr = ProfileManager(home_root=home)
    mgr.update_profile(UpdateProfileRequest(current_focus="UNIQUE-EDIT-FOCUS"))
    assert "UNIQUE-EDIT-FOCUS" in provider.get_voice_guide(home_root=home)
    assert "UNIQUE-EDIT-FOCUS" in provider.get_voice_guide(home_root=home)


def test_seed_change_still_propagates_and_keeps_bak(tmp_path):
    seed, runtime = tmp_path / "s.md", tmp_path / "r.md"
    seed.write_text("v1", encoding="utf-8")
    paths.sync_seed(seed, runtime)
    runtime.write_text("user edit", encoding="utf-8")
    paths.sync_seed(seed, runtime)
    assert runtime.read_text(encoding="utf-8") == "user edit"
    seed.write_text("v2", encoding="utf-8")
    paths.sync_seed(seed, runtime)
    assert runtime.read_text(encoding="utf-8") == "v2"
    assert (tmp_path / "r.md.bak").read_text(encoding="utf-8") == "user edit"


def test_legacy_runtime_without_sidecar_refreshes_then_records(tmp_path):
    seed, runtime = tmp_path / "s.md", tmp_path / "r.md"
    seed.write_text("seed", encoding="utf-8")
    runtime.write_text("old legacy", encoding="utf-8")
    paths.sync_seed(seed, runtime)
    assert runtime.read_text(encoding="utf-8") == "seed"
    assert (tmp_path / "r.md.bak").read_text(encoding="utf-8") == "old legacy"
    assert (tmp_path / "r.md.seed-sha256").is_file()
    runtime.write_text("edit", encoding="utf-8")
    paths.sync_seed(seed, runtime)
    assert runtime.read_text(encoding="utf-8") == "edit"


# --- 2. seed rules keep their governed status --------------------------------

def test_rejected_seed_rule_stays_rejected_and_no_duplicates(home):
    conn = connect(":memory:")
    first = provider.get_governed_rules(conn, home_root=home)
    assert first and len(first) == len({r.lower() for r in first})
    victim = first[0]
    conn.execute("UPDATE lessons SET status='rejected' WHERE rule_text=?", (victim,))
    conn.commit()
    again = provider.get_governed_rules(conn, home_root=home)
    assert victim not in again
    assert conn.execute(
        "SELECT status FROM lessons WHERE rule_text=?", (victim,)
    ).fetchone()["status"] == "rejected"
    assert len(again) == len({r.lower() for r in again})
    assert len(again) == len(first) - 1


# --- 3. stable embeddings ------------------------------------------------------

def test_embedding_identical_across_hash_seeds():
    code = (
        "from content_machine.lessons.store import DefaultEmbedder;"
        "print(DefaultEmbedder().encode('open with a concrete date').tolist())"
    )
    outs = []
    for seed in ("1", "2"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        outs.append(subprocess.run([sys.executable, "-c", code], env=env,
                                   capture_output=True, text=True, check=True).stdout)
    assert outs[0] == outs[1]


def test_conflict_detected_despite_garbage_stored_blob():
    conn = connect(":memory:")
    store = LessonsStore(db_conn=conn)
    rid = store.propose("End the post on the operational takeaway for the reader.", "p").rule_id
    store.approve(rid)
    conn.execute("UPDATE lessons SET embedding=? WHERE id=?",
                 (np.arange(7, dtype=np.float32).tobytes(), rid))
    conn.commit()
    res = store.propose("End the post on the operational takeaway for the reader always.", "p2")
    assert res.is_conflict and res.conflict_rule_id == rid


# --- 4. guarded transitions ------------------------------------------------------

def _store():
    conn = connect(":memory:")
    return LessonsStore(db_conn=conn), conn


def test_approve_reject_unknown_id():
    store, _ = _store()
    with pytest.raises(RuleNotFound):
        store.approve(999)
    with pytest.raises(RuleNotFound):
        store.reject(999)


def test_approve_only_from_pending_and_reject_twice_fails():
    store, _ = _store()
    rid = store.propose("Rule alpha unique.", "p").rule_id
    store.approve(rid)
    with pytest.raises(InvalidRuleTransition):
        store.approve(rid)
    store.reject(rid)  # active -> rejected
    with pytest.raises(InvalidRuleTransition):
        store.reject(rid)
    with pytest.raises(InvalidRuleTransition):
        store.approve(rid)


def test_approve_respects_cap():
    store, conn = _store()
    store.cap = 1
    a = store.propose("First zebra rule.", "p").rule_id
    store.approve(a)
    # insert pending directly: propose() refuses once the cap is reached
    conn.execute("INSERT INTO lessons(rule_text, status) VALUES ('second quokka rule', 'pending')")
    conn.commit()
    b = conn.execute("SELECT id FROM lessons WHERE status='pending'").fetchone()["id"]
    with pytest.raises(RuleCapExceeded):
        store.approve(b)
    assert conn.execute("SELECT status FROM lessons WHERE id=?", (b,)).fetchone()[0] == "pending"


def test_propose_exact_duplicate_returns_conflict_not_integrity_error():
    store, _ = _store()
    first = store.propose("Exactly the same rule.", "p")
    dup = store.propose("Exactly the same rule.", "p2")
    assert dup.is_conflict and not dup.inserted
    assert dup.conflict_rule_id == first.rule_id == dup.rule_id
