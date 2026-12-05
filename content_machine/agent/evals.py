"""Agent eval suite: golden cases, deterministic checks, offline replay or live.

Each case is a JSON file under ``evals/cases``: the item's material, the
answers the "author" gives, what must hold for the final draft, and a cassette
of recorded model outputs. Offline mode replays the cassette through the REAL
agent code (graph, research loop, quote verification, grounding scoring,
routing, HTTP endpoints); only the model responses are scripted. That makes it
a deterministic CI regression gate. Live mode ignores the cassette and calls
the configured free providers, so the same checks measure real model quality.

Run: ``python -m content_machine eval [--live] [--record]``.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CASES = REPO_ROOT / "evals" / "cases"
DEFAULT_HISTORY = REPO_ROOT / "evals" / "history.jsonl"
MAX_ADVANCE_CALLS = 40


class ScriptedRouter:
    """Returns recorded model outputs in order; fails loudly when it runs out."""

    def __init__(self, outputs: list):
        self.outputs = list(outputs)
        self.calls = 0

    def complete(self, models, prompt, **kwargs):
        self.calls += 1
        if not self.outputs:
            raise RuntimeError("cassette exhausted: the agent made more model calls than recorded")
        return self.outputs.pop(0)


def load_cases(directory: Path | str = DEFAULT_CASES) -> list[dict]:
    cases = []
    for path in sorted(Path(directory).glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        case.setdefault("id", path.stem)
        cases.append(case)
    return cases


def _advice(snapshot, score: float, actions: list[str]) -> dict:
    from content_machine.council.loop import _composites
    from content_machine.schemas import CouncilScores

    notes = actions or ["No change needed"]
    judges = {slot: CouncilScores(narrative=score, velocity=score, depth=score, slop_purity=score,
                                  threshold_met=score >= 9, verdict="pass" if score >= 9 else "revise",
                                  required_actions=notes)
              for slot in ("narrative", "punch", "depth")}
    return {"actions": {"required_actions": list(actions), "notes": []},
            "score_basis": {"input_version_id": snapshot.version_id, "normalized": None,
                            "raw": {"scale": [0, 10], "composite": _composites(judges),
                                    "judges": {k: v.model_dump(mode="json") for k, v in judges.items()}}},
            "proposals": []}


def cassette_providers(case: dict) -> dict:
    """Providers that replay the case cassette through the real step code."""
    from content_machine.agent.grounding import check_grounding
    from content_machine.agent.research import research_claim

    tape = case["cassette"]
    drafts = list(tape["drafts"])
    reviews = list(tape["reviews"])
    groundings = list(tape.get("grounding", []))
    research = {claim: list(steps) for claim, steps in tape.get("research", {}).items()}

    def planner(snapshot, **_):
        return tape["brief"]

    def researcher(payload, **_):
        steps = research.get(payload["claim"]["text"], [{"action": "unsupported", "reason": "not recorded"}])
        return research_claim(payload["claim"], payload["passages"], ScriptedRouter(steps), ["cassette"])

    def generator(snapshot, guidance=None, **_):
        return {"segments": drafts.pop(0)}

    def reviewer(snapshot, **_):
        review = reviews.pop(0)
        return _advice(snapshot, review["score"], review.get("actions", []))

    def grounder(payload, **_):
        report = groundings.pop(0) if groundings else {"claims": []}
        return check_grounding(payload["segments"], payload["pack"], ScriptedRouter([report]), ["cassette"])

    return {"agent_planner": planner, "agent_researcher": researcher, "agent_grounder": grounder,
            "workflow_generator": generator, "workflow_reviewer": reviewer}


@contextmanager
def _isolated_app(providers: dict | None):
    """The real FastAPI app on a throwaway database, as one local creator."""
    from fastapi.testclient import TestClient
    from langgraph.checkpoint.memory import InMemorySaver

    from content_machine.api.app import app
    from content_machine.storage.db import connect
    from content_machine.workflow.schemas import Principal

    home = tempfile.TemporaryDirectory(prefix="cm-eval-")
    previous_home = os.environ.get("CONTENT_MACHINE_HOME")
    os.environ["CONTENT_MACHINE_HOME"] = home.name
    db_path = Path(home.name) / "eval.db"
    connections = []

    def factory():
        conn = connect(db_path)
        connections.append(conn)
        return conn

    owner = Principal(owner_id="eval_owner", mode="hosted_verified")  # injected seam, unmetered locally
    names = ["workflow_connection_factory", "workflow_authenticator", "agent_checkpointer",
             *(providers or {}).keys()]
    saved = {name: getattr(app.state, name) for name in names if hasattr(app.state, name)}
    app.state.workflow_connection_factory = factory
    app.state.workflow_authenticator = lambda request: owner
    app.state.agent_checkpointer = InMemorySaver()
    for name, provider in (providers or {}).items():
        setattr(app.state, name, provider)
    client = TestClient(app)
    try:
        yield client
    finally:
        client.close()
        for name in names:
            if name in saved:
                setattr(app.state, name, saved[name])
            elif hasattr(app.state, name):
                delattr(app.state, name)
        for conn in connections:
            conn.close()
        if previous_home is None:
            os.environ.pop("CONTENT_MACHINE_HOME", None)
        else:
            os.environ["CONTENT_MACHINE_HOME"] = previous_home
        home.cleanup()


def _drive(client, case: dict) -> tuple[dict, dict, list[str]]:
    """Create the item, run the agent to a terminal state, answer pauses like the author."""
    headers = {"Idempotency-Key": f"eval-{case['id']}-create"}
    item = client.post("/api/workflow/items", headers=headers, json={
        "title": case["title"], "destination": case["destination"], "format": case["format"]}).json()["item"]
    context = {"notes": case.get("notes", ""), "experience": case.get("experience"),
               "interpretation": case.get("interpretation"), "preference_snapshot_id": None,
               "sources": [{"source_id": f"s{i}", "url": s["url"], "title": s["title"], "excerpt": s["excerpt"],
                            "fetched_at": "2026-12-01T00:00:00.000Z"} for i, s in enumerate(case.get("sources", []))]}
    saved = client.patch(f"/api/workflow/items/{item['item_id']}", headers={"Idempotency-Key": f"eval-{case['id']}-ctx"},
                         json={"expected_revision": 1, "context": context})
    saved.raise_for_status()
    run = client.post(f"/api/workflow/agent/items/{item['item_id']}/runs",
                      json={"auto_approve_brief": False, "ask_author": True}).json()
    run_id = run["run"]["run_id"]
    pauses: list[str] = []
    view = run
    for _ in range(MAX_ADVANCE_CALLS):
        status = view["run"]["status"]
        if status in ("ready_for_approval", "failed", "cancelled", "waiting_for_quota"):
            break
        if status == "waiting_for_input":
            kind = view["pending_input"]["kind"]
            pauses.append(kind)
            if kind == "approve_brief":
                body = {"action": "approve", "max_steps": 20}
            else:
                answers = case.get("author_answers", {})
                given = {str(q["index"]): answers[q["claim"]] for q in view["pending_input"]["questions"]
                         if q["claim"] in answers}
                body = {"action": "answer", "answers": given, "max_steps": 20} if given else \
                    {"action": "skip", "max_steps": 20}
            view = client.post(f"/api/workflow/agent/runs/{run_id}/resume", json=body).json()
        else:
            view = client.post(f"/api/workflow/agent/runs/{run_id}/advance", json={"max_steps": 20}).json()
    final = client.get(f"/api/workflow/items/{item['item_id']}").json()["item"]
    return view, final, pauses


def check_case(case: dict, view: dict, final_item: dict, pauses: list[str]) -> list[dict]:
    """Deterministic checks that hold for any model, offline or live."""
    from content_machine.humanize.constants import BANNED_AI_PHRASES
    from content_machine.humanize.sanitizer import check_author_invariants
    from content_machine.workflow.artifact_validation import validate_final_artifact
    from content_machine.workflow.schemas import Artifact

    expect = case.get("expect", {})
    outcome = view.get("outcome") or {}
    segments = final_item["artifact"]["segments"]
    text = "\n\n".join(segments)
    lower = text.lower()
    results = []

    def add(name: str, passed: bool, detail: str = "") -> None:
        results.append({"check": name, "passed": bool(passed), "detail": detail})

    status = view["run"]["status"]
    add("terminates_ready", status == expect.get("status", "ready_for_approval"),
        f"status={status} error={(view['run'].get('error') or {}).get('code')}")
    try:
        validate_final_artifact(Artifact(segments=segments), case["destination"], case["format"])
        add("platform_limits", True)
    except Exception as error:  # noqa: BLE001 - any validation failure is a failed check
        add("platform_limits", False, str(error)[:200])
    hits = [p for p in BANNED_AI_PHRASES if p.lower() in lower]
    add("no_banned_phrases", not hits, ", ".join(hits[:5]))
    violations = check_author_invariants(text)
    add("author_invariants", not violations, "; ".join(violations))
    unsupported = outcome.get("unsupported_claims") or []
    add("draft_claims_grounded", not unsupported, "; ".join(unsupported[:5]))
    leaked = [s for s in expect.get("absent", []) if s.lower() in lower]
    add("unsupported_facts_absent", not leaked, ", ".join(leaked))
    missing = [s for s in expect.get("present", []) if s.lower() not in lower]
    add("supported_facts_present", not missing, ", ".join(missing))
    if "asks_author" in expect:
        asked = "author_questions" in pauses
        add("asks_author_when_needed", asked == expect["asks_author"], f"asked={asked}")
    drafts = outcome.get("drafts") or 0
    limit = expect.get("max_drafts", 3)
    add("revision_budget", drafts <= limit, f"drafts={drafts} limit={limit}")
    research_turns = [sum(1 for t in (e["data"].get("trace") or []) if "model" in t)
                      for e in view.get("events", []) if e["node"] == "research_claim"]
    add("research_budget", all(turns <= 2 for turns in research_turns), f"turns={research_turns}")
    if "route_reasons" in expect:
        reasons = [e["data"].get("reason") for e in view.get("events", []) if e["node"] == "route"]
        add("route_reasons", reasons == expect["route_reasons"], f"reasons={reasons}")
    return results


def run_case(case: dict, *, live: bool = False) -> dict:
    providers = None if live else cassette_providers(case)
    started = time.monotonic()
    with _isolated_app(providers) as client:
        view, final, pauses = _drive(client, case)
    checks = check_case(case, view, final, pauses)
    if live:  # cassette-shaped expectations do not apply to a real model's path
        checks = [c for c in checks if c["check"] != "route_reasons"]
    return {"id": case["id"], "passed": all(c["passed"] for c in checks), "checks": checks,
            "grounded_rate": (view.get("outcome") or {}).get("grounded_rate"),
            "drafts": (view.get("outcome") or {}).get("drafts"),
            "seconds": round(time.monotonic() - started, 2)}


def run_suite(cases_dir: Path | str = DEFAULT_CASES, *, live: bool = False) -> dict[str, Any]:
    results = [run_case(case, live=live) for case in load_cases(cases_dir)]
    checks: dict[str, list[bool]] = {}
    for result in results:
        for check in result["checks"]:
            checks.setdefault(check["check"], []).append(check["passed"])
    rates = [r["grounded_rate"] for r in results if isinstance(r["grounded_rate"], (int, float))]
    return {
        "mode": "live" if live else "offline",
        "cases": len(results),
        "passed": sum(r["passed"] for r in results),
        "pass_rate": round(sum(r["passed"] for r in results) / len(results), 3) if results else 0.0,
        "mean_grounded_rate": round(sum(rates) / len(rates), 3) if rates else None,
        "checks": {name: {"passed": sum(v), "total": len(v)} for name, v in sorted(checks.items())},
        "results": results,
    }


def append_history(report: dict, path: Path | str = DEFAULT_HISTORY, *, commit: str | None = None) -> None:
    line = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "commit": commit, "mode": report["mode"],
            "cases": report["cases"], "pass_rate": report["pass_rate"],
            "mean_grounded_rate": report["mean_grounded_rate"]}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(line) + "\n")
