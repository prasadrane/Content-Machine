"""The editorial agent as a LangGraph StateGraph over plain-code nodes.

    plan -> brief_gate (interrupt: you approve, edit or cancel the brief)
         -> draft (generate operation + save as a new working version)
         -> review (Council review operation)
         -> route (code policy) -> draft again | finish

Design rules:
* Nodes are plain functions of (state, config). Request-scoped dependencies
  (connection, principal, providers, budgets) arrive through
  ``config["configurable"]["agent_ctx"]`` and are never checkpointed.
* Every model call goes through the existing workflow operations, so it is
  frozen against an immutable version, metered by ProviderExecution and
  idempotent by request id. A retried node replays a completed operation
  instead of calling the model again.
* Writes happen only in nodes without an interrupt, because LangGraph re-runs
  an interrupted node from its start when resumed.
* The graph never approves. It ends at "ready for your approval".
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from content_machine.agent.brief import validate_brief, writer_guidance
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


class AgentState(TypedDict, total=False):
    item_id: str
    options: dict
    brief: dict | None
    brief_decision: str | None
    round: int
    composites: list[float]
    last_actions: list[str]
    route: dict | None
    outcome: dict | None
    last_event: dict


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
    execution_factory: Callable[[str], Any]
    gate: float = 9.0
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


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

def plan_node(state: AgentState, config) -> dict:
    ctx = _ctx(config)
    planner = _require(ctx.planner, "agent_planner_unavailable",
                       "AI planning is unavailable. You can still draft manually.")
    snapshot = _current_snapshot(ctx, state["item_id"])
    execution = ctx.execution_factory(f"plan_{ctx.run_id}_a{ctx.attempt}")
    brief = validate_brief(execution.invoke(planner, snapshot))
    calls = list(getattr(execution, "calls", None) or [])
    return {"brief": brief, "last_event": {
        "summary": f"Planned the angle: {brief['angle'][:160]}",
        "brief": brief, "provider_calls": _calls_summary(calls)}}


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
    revision_requests = state.get("last_actions") if number > 1 else None
    guidance = writer_guidance(state.get("brief"), revision_requests)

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
    return {"round": number, "last_event": {
        "summary": (f"Wrote draft {number}" + (" from your brief" if number == 1 else
                    f" addressing {len(revision_requests or [])} review notes")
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
    decision = decide(
        state.get("composites", []), state.get("last_actions", []), gate=ctx.gate,
        revisions_done=max(0, state.get("round", 1) - 1),
        max_revisions=int(options.get("max_revisions", DEFAULT_MAX_REVISIONS)),
    )
    labels = {
        "passed_gate": f"Passed the {ctx.gate:.1f} quality gate.",
        "max_revisions": "Reached the revision limit; stopping with the best effort.",
        "stalled": "Scores stopped improving; stopping instead of spending more quota.",
        "no_actions": "The council gave no concrete notes to act on.",
        "needs_revision": "Revising against the council's notes.",
    }
    return {"route": decision.as_dict(),
            "last_event": {"summary": labels[decision.reason], **decision.as_dict()}}


def finish_node(state: AgentState, config) -> dict:
    composites = state.get("composites", [])
    outcome = {"status": "ready_for_approval", "reason": (state.get("route") or {}).get("reason"),
               "composite": composites[-1] if composites else None, "drafts": state.get("round", 0)}
    return {"outcome": outcome, "last_event": {
        "summary": "Ready for your approval. The agent does not approve or publish.", **outcome}}


# ---------------------------------------------------------------------------
# Wiring
# ---------------------------------------------------------------------------

def _after_brief(state: AgentState) -> str:
    return END if state.get("brief_decision") == "cancelled" else "draft"


def _after_route(state: AgentState) -> str:
    return "draft" if (state.get("route") or {}).get("action") == "revise" else "finish"


def build_graph(checkpointer=None):
    graph = StateGraph(AgentState)
    graph.add_node("plan", plan_node)
    graph.add_node("brief_gate", brief_gate_node)
    graph.add_node("draft", draft_node)
    graph.add_node("review", review_node)
    graph.add_node("route", route_node)
    graph.add_node("finish", finish_node)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "brief_gate")
    graph.add_conditional_edges("brief_gate", _after_brief, ["draft", END])
    graph.add_edge("draft", "review")
    graph.add_edge("review", "route")
    graph.add_conditional_edges("route", _after_route, ["draft", "finish"])
    graph.add_edge("finish", END)
    return graph.compile(checkpointer=checkpointer)


NODE_ORDER = ("plan", "brief_gate", "draft", "review", "route", "finish")
