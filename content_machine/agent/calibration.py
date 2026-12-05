"""Judge calibration: do the Council's scores agree with the author's taste?

Input: drafts the author labelled accept/reject (``evals/labels.csv`` with
``text,label`` columns) and each judge's 0-10 score for those drafts. Output,
per judge and for the composite: the pass threshold that best separates the
author's labels, its accuracy and Cohen's kappa (agreement beyond chance).

A judge whose best kappa is near zero is not tracking the author and should be
dropped or reweighted; the gate in config.json should come from this data, not
from the 9.0 default. Picking the best threshold on the same drafts is
optimistic, especially below ~50 labels, so treat small-sample kappas as an
upper bound and re-check on new labels before changing the gate.
"""
from __future__ import annotations

import csv
from pathlib import Path

THRESHOLDS = [round(5.0 + 0.25 * i, 2) for i in range(21)]  # 5.0 .. 10.0


def cohen_kappa(predicted: list[bool], actual: list[bool]) -> float:
    if len(predicted) != len(actual) or not actual:
        raise ValueError("kappa needs two equal, non-empty label lists")
    n = len(actual)
    observed = sum(p == a for p, a in zip(predicted, actual)) / n
    p_yes = (sum(predicted) / n) * (sum(actual) / n)
    p_no = (1 - sum(predicted) / n) * (1 - sum(actual) / n)
    expected = p_yes + p_no
    return 1.0 if expected == 1 else round((observed - expected) / (1 - expected), 3)


def best_threshold(scores: list[float], labels: list[bool]) -> dict:
    """The threshold with the highest kappa (ties: the higher, stricter bar)."""
    best = None
    for threshold in THRESHOLDS:
        predicted = [score >= threshold for score in scores]
        kappa = cohen_kappa(predicted, labels)
        accuracy = round(sum(p == a for p, a in zip(predicted, labels)) / len(labels), 3)
        candidate = {"threshold": threshold, "kappa": kappa, "accuracy": accuracy}
        if best is None or kappa >= best["kappa"]:
            best = candidate
    return best


def calibrate(judge_scores: dict[str, list[float]], labels: list[bool]) -> dict:
    """Per-judge and composite calibration report."""
    if not judge_scores:
        raise ValueError("no judge scores")
    n = len(labels)
    if any(len(scores) != n for scores in judge_scores.values()):
        raise ValueError("every judge needs one score per labelled draft")
    composite = [sum(scores[i] for scores in judge_scores.values()) / len(judge_scores) for i in range(n)]
    report = {"drafts": n, "accepted": sum(labels),
              "judges": {judge: best_threshold(scores, labels) for judge, scores in sorted(judge_scores.items())},
              "composite": best_threshold(composite, labels)}
    report["weak_judges"] = [judge for judge, result in report["judges"].items() if result["kappa"] < 0.2]
    return report


def load_labels(path: Path | str) -> list[dict]:
    """Rows of {text, accepted}; label accepts accept/reject, yes/no, 1/0."""
    rows = []
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            label = (row.get("label") or "").strip().lower()
            if label not in {"accept", "reject", "yes", "no", "1", "0"}:
                raise ValueError(f"unrecognised label {label!r}; use accept or reject")
            rows.append({"text": row["text"], "accepted": label in {"accept", "yes", "1"}})
    if len(rows) < 10:
        raise ValueError("label at least 10 drafts (50 recommended) before calibrating")
    return rows


def score_with_council(texts: list[str], cfg, router, rubric_text: str) -> dict[str, list[float]]:
    """Live: score each labelled draft with every configured judge (spends quota)."""
    from content_machine.council.loop import _composite, _evaluate_once

    per_judge: dict[str, list[float]] = {}
    for text in texts:
        scores, _notes = _evaluate_once(cfg=cfg, router=router, rubric_text=rubric_text, draft=text)
        for slot in cfg.models.council:
            per_judge.setdefault(slot, []).append(_composite(scores[slot]) if slot in scores else 0.0)
    return per_judge
