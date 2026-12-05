"""Lessons embeddings must not change between processes.

The default embedder once bucketed tokens with the built-in hash(), which is
salted per process, so a rule stored by one server process could not be
compared with a new rule after a restart.
"""
import json
import os
import subprocess
import sys
import unittest

import numpy as np

from content_machine.lessons.store import DefaultEmbedder, LessonsStore
from content_machine.storage.db import connect

_SNIPPET = ("import json; from content_machine.lessons.store import DefaultEmbedder; "
            "print(json.dumps(DefaultEmbedder().encode('Open with a concrete date and event').tolist()))")


def _vector_in_subprocess(seed: str) -> list[float]:
    env = {**os.environ, "PYTHONHASHSEED": seed}
    out = subprocess.run([sys.executable, "-c", _SNIPPET], env=env, capture_output=True, text=True,
                         check=True, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return json.loads(out.stdout)


class EmbeddingStabilityTest(unittest.TestCase):
    def test_vectors_match_across_hash_seeds(self):
        self.assertEqual(_vector_in_subprocess("1"), _vector_in_subprocess("2"))

    def test_conflict_check_ignores_stale_stored_vectors(self):
        conn = connect(":memory:")
        store = LessonsStore(db_conn=conn)
        rule = "End the post on the operational takeaway for the reader."
        store.propose(rule=rule, project_id="p1")
        rule_id = conn.execute("SELECT id FROM lessons").fetchone()["id"]
        store.approve(rule_id)
        # Simulate a vector written by an older, incompatible embedder.
        garbage = np.random.default_rng(0).random(DefaultEmbedder.DIM).astype(np.float32).tobytes()
        conn.execute("UPDATE lessons SET embedding=? WHERE id=?", (garbage, rule_id))
        conn.commit()
        result = store.propose(rule=rule + " Always.", project_id="p2")
        self.assertTrue(result.is_conflict)
        self.assertEqual(result.conflict_rule_id, rule_id)


if __name__ == "__main__":
    unittest.main()
