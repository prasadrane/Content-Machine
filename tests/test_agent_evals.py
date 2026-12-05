"""The agent eval suite is a CI regression gate, and it must catch regressions.

Offline replay drives the real graph, endpoints, research verification,
grounding scoring and routing with recorded model outputs.
"""
import unittest
from unittest.mock import patch

from content_machine.agent import calibration, evals


class EvalSuiteTest(unittest.TestCase):
    def test_offline_suite_passes_every_case(self):
        report = evals.run_suite()
        failures = {r["id"]: [c for c in r["checks"] if not c["passed"]]
                    for r in report["results"] if not r["passed"]}
        self.assertEqual(failures, {})
        self.assertGreaterEqual(report["cases"], 9)

    def test_gate_catches_a_disabled_grounding_policy(self):
        from content_machine.agent import policy

        original = policy.decide

        def ignores_grounding(*args, unsupported=None, **kwargs):
            return original(*args, **kwargs)

        case = next(c for c in evals.load_cases() if c["id"].startswith("04_"))
        with patch("content_machine.agent.graph.decide", side_effect=ignores_grounding):
            result = evals.run_case(case)
        failed = {c["check"] for c in result["checks"] if not c["passed"]}
        self.assertIn("unsupported_facts_absent", failed)
        self.assertIn("route_reasons", failed)

    def test_gate_catches_a_researcher_that_accepts_paraphrases(self):
        case = next(c for c in evals.load_cases() if c["id"].startswith("05_"))
        with patch("content_machine.agent.research.quote_in", return_value=True):
            result = evals.run_case(case)
        failed = {c["check"] for c in result["checks"] if not c["passed"]}
        self.assertIn("asks_author_when_needed", failed)

    def test_history_line_is_appended(self):
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "h.jsonl"
            evals.append_history({"mode": "offline", "cases": 9, "pass_rate": 1.0, "mean_grounded_rate": 1.0},
                                 path, commit="abc123")
            line = json.loads(path.read_text().splitlines()[0])
        self.assertEqual((line["commit"], line["pass_rate"]), ("abc123", 1.0))

    def test_scripted_router_fails_loudly_when_exhausted(self):
        router = evals.ScriptedRouter([{"a": 1}])
        router.complete([], "p")
        with self.assertRaises(RuntimeError):
            router.complete([], "p")


class CalibrationTest(unittest.TestCase):
    labels = [True, True, True, False, False, False, True, False, True, False]

    def test_kappa_bounds(self):
        self.assertEqual(calibration.cohen_kappa(self.labels, self.labels), 1.0)
        flipped = [not label for label in self.labels]
        self.assertEqual(calibration.cohen_kappa(flipped, self.labels), -1.0)

    def test_finds_threshold_and_flags_a_judge_that_ignores_the_author(self):
        tracks = [9.3 if label else 7.5 for label in self.labels]
        # A judge that scores everything the same carries no signal about the author's taste.
        flat = [8.0] * len(self.labels)
        report = calibration.calibrate({"depth": tracks, "punch": flat}, self.labels)
        self.assertEqual(report["judges"]["depth"]["kappa"], 1.0)
        self.assertGreater(report["judges"]["depth"]["threshold"], 7.5)
        self.assertLessEqual(report["judges"]["depth"]["threshold"], 9.25)
        self.assertIn("punch", report["weak_judges"])
        self.assertEqual(report["drafts"], 10)

    def test_rejects_mismatched_input(self):
        with self.assertRaises(ValueError):
            calibration.calibrate({"a": [1.0]}, self.labels)

    def test_load_labels_validates_rows(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as handle:
            handle.write("text,label\n" + "".join(f"draft {i},{'accept' if i % 2 else 'reject'}\n" for i in range(10)))
        rows = calibration.load_labels(handle.name)
        self.assertEqual(sum(r["accepted"] for r in rows), 5)
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as handle:
            handle.write("text,label\nx,maybe\n")
        with self.assertRaises(ValueError):
            calibration.load_labels(handle.name)


if __name__ == "__main__":
    unittest.main()
