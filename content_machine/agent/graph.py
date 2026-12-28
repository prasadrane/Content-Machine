"""The editorial agent as a LangGraph StateGraph over plain-code nodes.

    plan -> brief_gate (interrupt: approve, edit or cancel the brief)
         -> research_claim x N (Send: one bounded researcher per claim, in parallel)
         -> author_gate (interrupt: answer questions for claims nothing supports)
         -> draft (generate operation + save as a new working version)
         -> review || ground (Council review and grounding critic, in parallel)
         -> route (code policy) -> draft again | finish

Design rules:
* Nodes are plain functions of (state, config). Request-scoped dependencies
  (connection, principal, providers, budgets) arrive through
  ``config["configurable"]["agent_ctx"]`` and are never checkpointed.
* Drafting and review go through the existing workflow operations, so they are
  frozen against an immutable version, metered by ProviderExecution and
  idempotent by request id. Nodes that run in parallel (research, grounding)
  never touch the database connection; they read state and call providers.
* Writes happen only in nodes without an interrupt, because LangGraph re-runs
  an interrupted node from its start when resumed.
* The graph never approves. It ends at "ready for your approval".
"""
from __future__ import annotations

import operator
from dataclasses import dataclass, field
from typing import Annotated, Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send, interrupt

from content_machine.agent.brief import validate_brief, writer_guidance
from content_machine.agent.grounding import evidence_pack
from content_machine.agent.material import build_passages
from content_machine.agent.policy import DEFAULT_MAX_REVISIONS, decide
from content_machine.workflow.artifact_validation import validate_final_artifact
from content_machine.workflow.context import build_editorial_snapshot
from content_machine.workflow.errors import WorkflowError
from content_machine.workflow.items import get_item, save_item
from content_machine.workflow.operations import (
    begin_operation, complete_operation, decode_editorial_snapshot, fail_operation,
)
from content_machine.workflow.persistence import atomic_write
from content_machine.workflow.reviews import record_review, validate_review_advice
from content_machine.workflow.schema_types import VersionPurpose
from content_machine.workflow.schemas import Artifact, ItemPatch
from content_machine.workflow.versions import freeze_version


MAX_RESEARCHED_CLAIMS = 6
MAX_AUTHOR_QUESTIONS = 3
MAX_ANSWER_CHARS = 1500


def _latest(_old, new):
    return new


class AgentState(TypedDict, total=False):
    item_id: str
    options: dict
    brief: dict | None
    brief_decision: str | None
    material: list[dict]
    evidence: Annotated[list[dict], operator.add]
    researched: bool
    round: int
    draft_segments: list[str]
    composites: list[float]
    last_actions: list[str]
    grounding: dict | None
    attempts: list[dict]
    revision_requests: list[str]
    route: dict | None
    outcome: dict | None
    # Parallel nodes each report an event in the same step, so last write wins.
    last_event: Annotated[dict, _latest]


@dataclass
class AgentContext:
    """Request-scoped dependencies for one advance call (never checkpointed)."""

    conn: Any
    principal: Any
    run_id: str
    attempt: int
    planner: Callable | None
    generator: Callable | None
    reviewer: Callable | None
    researcher: Callable | None
    grounder: Callable | None
    execution_factory: Callable[[str], Any]
    gate: float = 9.0
    concurrency: int | None = None
    calls: list = field(default_factory=list)


class AgentStepError(Exception):
    """A step failed with a recorded, user-safe error payload."""

    def __init__(self, error: dict):
        super().__init__(error.get("detail", "Agent step failed"))
        self.error = error


def _ctx(config) -> AgentContext:
    return config["configurable"]["agent_ctx"]


def _request_id(ctx: AgentContext, step: str) -> str:
    return f"agent:{ctx.run_id}:a{ctx.attempt}:{step}"


def _provider_error(error: Exception, detail: str, execution) -> dict:
    result = {"code": "provider_failed", "detail": detail}
    if isinstance(error, WorkflowError):
        result.update(code=error.code, detail=error.detail, status=error.status_code)
    if execution is not None and getattr(execution, "calls", None):
        result["provider_calls"] = execution.calls
    return result


def _require(provider, code: str, detail: str):
    if not callable(provider):
        raise WorkflowError(503, code, detail)
    return provider


def _current_snapshot(ctx: AgentContext, item_id: str):
    with atomic_write(ctx.conn):
        item = get_item(ctx.conn, ctx.principal, item_id)
        version = freeze_version(ctx.conn, ctx.principal, item_id, item.working_revision,
                                 VersionPurpose.REVIEW)
        return build_editorial_snapshot(ctx.conn, ctx.principal, item_id, version.version_id)


def _operation(ctx: AgentContext, item_id: str, kind: str, step: str, call, finish):
    """Run one metered, idempotent workflow operation and return its result dict."""
    item = get_item(ctx.conn, ctx.principal, item_id)
    claimed, created = begin_operation(ctx.conn, ctx.principal, item_id, item.working_revision,
                                       kind, _request_id(ctx, step))
    if not created:
        if claimed["state"] == "completed":
            return claimed["result"], True
        if claimed["state"] == "failed":
            raise AgentStepError(claimed.get("error") or {"code": "provider_failed",
                                                          "detail": "The AI step failed."})
        raise AgentStepError({"code": "operation_interrupted",
                              "detail": "An earlier attempt of this step was interrupted. Retry the run."})
    snapshot = decode_editorial_snapshot(claimed["editorial_snapshot"])
    execution = None
    try:
        execution = ctx.execution_factory(claimed["operation_id"])
        value = call(execution, snapshot)
    except Exception as error:
        failed = fail_operation(ctx.conn, ctx.principal, item_id, claimed["operation_id"],
                                _provider_error(error, f"The agent's {kind} step did not return a valid result.",
                                                execution))
        if isinstance(error, WorkflowError):
            raise
        raise AgentStepError(failed["error"]) from error
    calls = list(getattr(execution, "calls", None) or [])
    ctx.calls.extend(calls)
    operation = finish(claimed, value, calls)
    return operation["result"], False


def _calls_summary(calls: list) -> list[dict]:
    keep = ("provider", "route", "model", "dispatched", "outcome", "latency_ms")
    return [{k: c[k] for k in keep if k in c} for c in calls][:10]


def _performance_context(ctx: AgentContext) -> list[dict]:
    """Confirmed results of past posts, for the planner. Never fails the plan."""
    try:
        from content_machine.feedback import performance
        from content_machine.workflow.items import list_items

        titles = {item.item_id: item.title for item in list_items(ctx.conn, ctx.principal)}
        return performance.planner_context(performance.summary(ctx.conn, ctx.principal, titles=titles))
    except Exception:  # noqa: BLE001 - performance memory is optional context
        return []


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

def plan_node(state: AgentState, config) -> dict:
    ctx = _ctx(config)
    planner = _require(ctx.planner, "agent_planner_unavailable",
                       "AI planning is unavailable. You can still draft manually.")
    snapshot = _current_snapshot(ctx, state["item_id"])
    past = _performance_context(ctx)
    execution = ctx.execution_factory(f"plan_{ctx.run_id}_a{ctx.attempt}")
    brief = validate_brief(execution.invoke(planner, snapshot, **({"performance": past} if past else {})))
    calls = list(getattr(execution, "calls", None) or [])
    return {"brief": brief, "material": build_passages(snapshot), "last_event": {
        "summary": f"Planned the angle: {brief['angle'][:160]}"
                   + (f" (using results from {len(past)} past posts)" if past else ""),
        "brief": brief, "past_posts_used": len(past), "provider_calls": _calls_summary(calls)}}


def brief_gate_node(state: AgentState, config) -> dict:
    # No side effects before interrupt(): this node re-runs from its start on resume.
    if state.get("options", {}).get("auto_approve_brief"):
        return {"brief_decision": "auto_approved",
                "last_event": {"summary": "Brief approved automatically (run option)."}}
    answer = interrupt({"kind": "approve_brief", "brief": state.get("brief")})
    action = (answer or {}).get("action") if isinstance(answer, dict) else None
    if action == "approve":
        return {"brief_decision": "approved", "last_event": {"summary": "You approved the brief."}}
    if action == "edit":
        brief = validate_brief(answer.get("brief"))
        return {"brief": brief, "brief_decision": "edited",
                "last_event": {"summary": "You edited the brief.", "brief": brief}}
    return {"brief_decision": "cancelled",
            "outcome": {"status": "cancelled", "reason": "brief_cancelled"},
            "last_event": {"summary": "You cancelled the run at the brief."}}


def draft_node(state: AgentState, config) -> dict:
    ctx = _ctx(config)
    generator = _require(ctx.generator, "generation_unavailable",
                         "AI drafting is unavailable. You can write your draft manually.")
    item_id = state["item_id"]
    number = state.get("round", 0) + 1
    revision_requests = state.get("revision_requests") if number > 1 else None
    evidence = state.get("evidence", []) if state.get("researched") else None
    guidance = writer_guidance(state.get("brief"), revision_requests, evidence)

    def call(execution, snapshot):
        artifact = Artifact.model_validate(execution.invoke(generator, snapshot, guidance=guidance))
        validate_final_artifact(artifact, snapshot.destination, snapshot.format)
        return artifact

    def finish(claimed, artifact, calls):
        return complete_operation(ctx.conn, ctx.principal, item_id, claimed["operation_id"], {
            "artifact": artifact.model_dump(mode="json"),
            "input_version_id": claimed["input_version_id"],
            **({"provider_calls": calls} if calls else {}),
        })

    result, replayed = _operation(ctx, item_id, "generate", f"draft:{number}", call, finish)
    artifact = Artifact.model_validate(result["artifact"])
    item = get_item(ctx.conn, ctx.principal, item_id)
    if item.artifact != artifact:
        save_item(ctx.conn, ctx.principal, item_id,
                  ItemPatch(expected_revision=item.working_revision, artifact=artifact),
                  request_id=_request_id(ctx, f"save:{number}"))
    words = sum(len(segment.split()) for segment in artifact.segments)
    return {"round": number, "draft_segments": list(artifact.segments), "last_event": {
        "summary": (f"Wrote draft {number}" + (" from your brief" if number == 1 else
                    f" addressing {len(revision_requests or [])} notes")
                    + f" ({words} words) and saved it as a new version."),
        "round": number, "words": words, "replayed": replayed,
        "provider_calls": _calls_summary(result.get("provider_calls", []))}}


def review_node(state: AgentState, config) -> dict:
    ctx = _ctx(config)
    reviewer = _require(ctx.reviewer, "review_unavailable",
                        "Council review is unavailable. You can skip review and continue.")
    item_id = state["item_id"]
    number = state.get("round", 1)

    def call(execution, snapshot):
        return validate_review_advice(execution.invoke(reviewer, snapshot), snapshot)

    def finish(claimed, advice, calls):
        return record_review(ctx.conn, ctx.principal, item_id, claimed["operation_id"], advice,
                             provider_calls=calls or None)

    result, replayed = _operation(ctx, item_id, "review", f"review:{number}", call, finish)
    review = result.get("review") or {}
    composite = float(review["score_basis"]["raw"]["composite"])
    actions = list(review.get("actions", {}).get("required_actions", []))
    composites = list(state.get("composites", [])) + [composite]
    return {"composites": composites, "last_actions": actions, "last_event": {
        "summary": f"Council scored draft {number} at {composite:.1f}/10 with {len(actions)} notes.",
        "round": number, "composite": composite, "required_actions": actions[:10],
        "replayed": replayed}}


def route_node(state: AgentState, config) -> dict:
    ctx = _ctx(config)
    options = state.get("options", {})
    unsupported = list((state.get("grounding") or {}).get("unsupported", []))
    decision = decide(
        state.get("composites", []), state.get("last_actions", []), gate=ctx.gate,
        revisions_done=max(0, state.get("round", 1) - 1),
        max_revisions=int(options.get("max_revisions", DEFAULT_MAX_REVISIONS)),
        unsupported=unsupported,
    )
    requests = list(state.get("last_actions", []))
    requests += [f"Remove this claim or tie it to the supplied evidence: {claim}" for claim in unsupported]
    labels = {
        "passed_gate": f"Passed the {ctx.gate:.1f} quality gate with every claim grounded.",
        "max_revisions": "Reached the revision limit; stopping with the best effort.",
        "stalled": "Scores stopped improving; stopping instead of spending more quota.",
        "no_actions": "The council gave no concrete notes to act on.",
        "needs_revision": "Revising against the council's notes.",
        "unsupported_claims": f"Revising: {len(unsupported)} claim(s) have no supporting evidence.",
    }
    grounding = state.get("grounding") or {}
    attempt = {"round": state.get("round", 1), "segments": list(state.get("draft_segments", [])),
               "composite": (state.get("composites") or [None])[-1], "unsupported": unsupported,
               "grounded_rate": grounding.get("grounded_rate")}
    return {"route": decision.as_dict(), "revision_requests": requests,
            "attempts": [*state.get("attempts", []), attempt],
            "last_event": {"summary": labels[decision.reason], **decision.as_dict()}}


def _best_attempt(attempts: list[dict]) -> dict:
    """Fewest unsupported claims, then the highest score, then the latest."""
    return max(attempts, key=lambda a: (-len(a["unsupported"]), a["composite"] or 0.0, a["round"]))


def _restore(ctx: AgentContext, item_id: str, best: dict, latest: dict) -> bool:
    """Save the best draft again, unless the author has edited the latest one."""
    item = get_item(ctx.conn, ctx.principal, item_id)
    current = list(item.artifact.segments)
    if current == best["segments"]:
        return True  # an interrupted finish already restored it
    if current != latest["segments"]:
        return False
    save_item(ctx.conn, ctx.principal, item_id,
              ItemPatch(expected_revision=item.working_revision, artifact=Artifact(segments=best["segments"])),
              request_id=_request_id(ctx, "restore"))
    return True


def finish_node(state: AgentState, config) -> dict:
    # Runs saved before attempts were recorded finish with their latest draft.
    grounding = state.get("grounding") or {}
    attempts = state.get("attempts") or [{
        "round": state.get("round", 0), "segments": state.get("draft_segments", []),
        "composite": (state.get("composites") or [None])[-1],
        "unsupported": grounding.get("unsupported", []), "grounded_rate": grounding.get("grounded_rate")}]
    latest, best = attempts[-1], _best_attempt(attempts)
    restored = best is not latest and _restore(_ctx(config), state["item_id"], best, latest)
    kept = best if restored else latest
    outcome = {"status": "ready_for_approval", "reason": (state.get("route") or {}).get("reason"),
               "composite": kept["composite"], "drafts": state.get("round", 0), "kept_draft": kept["round"],
               "grounded_rate": kept["grounded_rate"], "unsupported_claims": kept["unsupported"]}
    why = ("had more claims without evidence" if len(latest["unsupported"]) > len(best["unsupported"])
           else "scored lower")
    note = f"Put draft {kept['round']} back because draft {latest['round']} {why}. " if restored else ""
    return {"outcome": outcome, "last_event": {
        "summary": note + "Ready for your approval. The agent does not approve or publish.",
        "restored": restored, **outcome}}


def research_claim_node(state: dict, config) -> dict:
    """One researcher (runs in parallel via Send). Never touches the database."""
    ctx = _ctx(config)
    claim = state["claim"]
    if not callable(ctx.researcher):
        result = {"claim": claim["text"], "expected": claim.get("support"), "status": "unsupported",
                  "evidence": None, "reason": "Research is unavailable.", "trace": []}
    else:
        execution = ctx.execution_factory(f"research_{ctx.run_id}_a{ctx.attempt}_{state['index']}")
        result = execution.invoke(ctx.researcher, {"claim": claim, "passages": state["material"]})
    verdict = "found support" if result["status"] == "supported" else "found no support"
    return {"evidence": [result], "last_event": {
        "summary": f"Researched \"{claim['text'][:90]}\": {verdict}.",
        "claim": claim["text"], "status": result["status"],
        "quote": (result.get("evidence") or {}).get("quote"), "trace": result.get("trace", [])[:6]}}


def _unanswered(state: AgentState) -> list[str]:
    evidence = state.get("evidence", [])
    supported = {e["claim"] for e in evidence if e.get("status") == "supported"}
    return list(dict.fromkeys(e["claim"] for e in evidence if e["claim"] not in supported))


def author_gate_node(state: AgentState, config) -> dict:
    # No side effects before interrupt(): this node re-runs from its start on resume.
    missing = _unanswered(state)[:MAX_AUTHOR_QUESTIONS]
    if not missing or not state.get("options", {}).get("ask_author", True):
        summary = ("Every claim has support in your material." if not missing else
                   f"{len(missing)} claim(s) lack support; the writer will leave them out.")
        return {"researched": True, "last_event": {"summary": summary, "unsupported": missing}}
    questions = [{"index": i, "claim": claim,
                  "question": f"Nothing in your notes or sources supports \"{claim}\". "
                              "What did you see or do that backs it? Leave blank to drop it."}
                 for i, claim in enumerate(missing)]
    answer = interrupt({"kind": "author_questions", "questions": questions})
    answers = (answer or {}).get("answers", {}) if isinstance(answer, dict) else {}
    added = []
    for item in questions:
        text = str(answers.get(str(item["index"]), "") or "").strip()[:MAX_ANSWER_CHARS]
        if text:
            added.append({"claim": item["claim"], "expected": "experience", "status": "supported",
                          "evidence": {"passage_id": f"author:{item['index']}", "kind": "author",
                                       "label": "Your answer", "quote": text},
                          "reason": None, "trace": [{"tool": "ask_author"}]})
    return {"researched": True, "evidence": added, "last_event": {
        "summary": f"You answered {len(added)} of {len(questions)} questions; unanswered claims are dropped.",
        "answered": len(added), "asked": len(questions)}}


def ground_node(state: AgentState, config) -> dict:
    """Grounding critic (runs in parallel with review). Never touches the database."""
    ctx = _ctx(config)
    number = state.get("round", 1)
    if not callable(ctx.grounder):
        return {"grounding": None, "last_event": {"summary": "Grounding check unavailable; skipped."}}
    pack = evidence_pack(state.get("evidence", []))
    execution = ctx.execution_factory(f"ground_{ctx.run_id}_a{ctx.attempt}_{number}")
    report = execution.invoke(ctx.grounder, {"segments": state.get("draft_segments", []), "pack": pack})
    unsupported = report.get("unsupported", [])
    return {"grounding": report, "last_event": {
        "summary": (f"Grounding check on draft {number}: every claim is backed by evidence." if not unsupported
                    else f"Grounding check on draft {number}: {len(unsupported)} claim(s) without evidence."),
        "round": number, "grounded_rate": report.get("grounded_rate"), "unsupported": unsupported[:10]}}


# ---------------------------------------------------------------------------
# Wiring
# ---------------------------------------------------------------------------

def _after_brief(state: AgentState):
    if state.get("brief_decision") == "cancelled":
        return END
    claims = (state.get("brief") or {}).get("claims", [])[:int(state.get("options", {}).get("max_claims", MAX_RESEARCHED_CLAIMS))]
    if not claims:
        return "author_gate"
    material = state.get("material", [])
    return [Send("research_claim", {"claim": claim, "index": index, "material": material})
            for index, claim in enumerate(claims)]


def _after_route(state: AgentState) -> str:
    return "draft" if (state.get("route") or {}).get("action") == "revise" else "finish"


def build_graph(checkpointer=None):
    graph = StateGraph(AgentState)
    graph.add_node("plan", plan_node)
    graph.add_node("brief_gate", brief_gate_node)
    graph.add_node("research_claim", research_claim_node)
    graph.add_node("author_gate", author_gate_node)
    graph.add_node("draft", draft_node)
    graph.add_node("review", review_node)
    graph.add_node("ground", ground_node)
    graph.add_node("route", route_node)
    graph.add_node("finish", finish_node)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "brief_gate")
    graph.add_conditional_edges("brief_gate", _after_brief, ["research_claim", "author_gate", END])
    graph.add_edge("research_claim", "author_gate")
    graph.add_edge("author_gate", "draft")
    graph.add_edge("draft", "review")
    graph.add_edge("draft", "ground")
    graph.add_edge(["review", "ground"], "route")
    graph.add_conditional_edges("route", _after_route, ["draft", "finish"])
    graph.add_edge("finish", END)
    return graph.compile(checkpointer=checkpointer)


NODE_ORDER = ("plan", "brief_gate", "research_claim", "author_gate", "draft", "review", "ground",
              "route", "finish")
