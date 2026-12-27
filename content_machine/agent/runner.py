"""Start, advance and resume agent runs one step at a time.

Each advance call claims the run's lease, streams the graph for at most
``max_steps`` node completions (or until a time budget runs out), records one
timeline event per finished node, and returns. LangGraph's checkpointer keeps
the state between calls, so a run that takes minutes fits inside a 60-second
serverless request limit: the UI (or a scheduler) simply calls advance again.

Failure handling:
* A free-tier quota error parks the run as ``waiting_for_quota``; the next
  advance retries the step with fresh request ids.
* Any other step error marks the run ``failed`` with a user-safe message; an
  advance with ``retry=True`` resumes from the last checkpoint.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from langgraph.types import Command

from content_machine.agent import storage
from content_machine.agent.graph import AgentContext, AgentStepError, build_graph
from content_machine.workflow.errors import WorkflowError

logger = logging.getLogger(__name__)

QUOTA_CODES = {"guest_budget_exhausted", "guest_budget_subject_exhausted",
               "guest_budget_busy", "guest_budget_subject_busy", "ai_rate_limited"}
DEFAULT_DEADLINE_S = 40.0
MAX_STEPS = 20
# Free tiers cap concurrent calls (Gemini: 4 in flight), so fan-out is bounded.
MAX_CONCURRENCY = 3
RESUME_ACTIONS = {
    "approve_brief": ("approve", "edit", "cancel"),
    "author_questions": ("answer", "skip"),
}
INTERRUPT_EVENTS = {
    "approve_brief": ("brief_gate", "Waiting for you to approve the brief."),
    "author_questions": ("author_gate", "Waiting for your answers about unsupported claims."),
}

_graph_lock = threading.Lock()
_savers: dict[str, Any] = {}


def default_checkpointer():
    """A process-wide SQLite checkpointer under CONTENT_MACHINE_HOME."""
    from langgraph.checkpoint.sqlite import SqliteSaver
    from content_machine.storage.paths import home_root

    path = Path(home_root()) / "agent_checkpoints.sqlite"
    key = str(path)
    with _graph_lock:
        saver = _savers.get(key)
        if saver is None:
            path.parent.mkdir(parents=True, exist_ok=True)
            saver = SqliteSaver(sqlite3.connect(key, check_same_thread=False))
            _savers[key] = saver
        return saver


def compiled_graph(checkpointer):
    # Kept on the saver, so a request-scoped (hosted) saver takes its graph with it.
    with _graph_lock:
        graph = getattr(checkpointer, "_agent_graph", None)
        if graph is None:
            graph = checkpointer._agent_graph = build_graph(checkpointer)
        return graph


def _config(run_id: str, ctx: AgentContext | None = None) -> dict:
    configurable: dict = {"thread_id": run_id}
    if ctx is not None:
        configurable["agent_ctx"] = ctx
    return {"configurable": configurable, "max_concurrency": (ctx.concurrency if ctx else None) or MAX_CONCURRENCY}


def pending_input(state) -> dict | None:
    for task in getattr(state, "tasks", ()) or ():
        for item in getattr(task, "interrupts", ()) or ():
            return {"interrupt_id": item.id, **(item.value if isinstance(item.value, dict) else {"value": item.value})}
    return None


def run_view(conn, principal, run_id: str, checkpointer) -> dict:
    run = storage.get_run(conn, principal, run_id)
    graph = compiled_graph(checkpointer)
    state = graph.get_state(_config(run_id))
    values = dict(state.values or {})
    return {
        "run": run,
        "brief": values.get("brief"),
        "composites": values.get("composites", []),
        "evidence": [{k: e.get(k) for k in ("claim", "status", "evidence", "reason")}
                     for e in values.get("evidence", [])],
        "grounding": values.get("grounding"),
        "outcome": values.get("outcome"),
        "pending_input": pending_input(state) if run["status"] == "waiting_for_input" else None,
        "next": list(state.next or ()),
        "events": storage.list_events(conn, principal, run_id),
    }


def _error_payload(error: Exception) -> dict:
    if isinstance(error, WorkflowError):
        return {"code": error.code, "detail": error.detail, "status": error.status_code}
    if isinstance(error, AgentStepError):
        keep = {k: v for k, v in error.error.items() if k in ("code", "detail", "status")}
        return keep or {"code": "agent_step_failed", "detail": "An agent step failed."}
    from content_machine.router.diagnose import explain, find_routing_failure

    routing = find_routing_failure(error)
    if routing is not None:
        code, detail = explain(routing)
        return {"code": code, "detail": detail + " Your saved draft is preserved."}
    return {"code": "agent_step_failed", "detail": "An agent step failed. Your saved draft is preserved."}


def advance(conn, principal, run_id: str, *, checkpointer, context_factory,
            max_steps: int = 1, deadline_s: float = DEFAULT_DEADLINE_S,
            resume: dict | None = None, retry: bool = False, clock=time.monotonic) -> dict:
    """Run the graph forward by up to ``max_steps`` finished nodes."""
    if not 1 <= max_steps <= MAX_STEPS:
        raise WorkflowError(422, "invalid_request", f"max_steps must be between 1 and {MAX_STEPS}")
    run = storage.get_run(conn, principal, run_id)
    status = run["status"]
    if status in ("ready_for_approval", "cancelled"):
        return run_view(conn, principal, run_id, checkpointer)
    if status == "failed" and not retry:
        raise WorkflowError(409, "run_failed", "This run failed. Retry it or start a new run.")
    if resume is not None and status != "waiting_for_input":
        raise WorkflowError(409, "no_pending_input", "This run is not waiting for your input.")
    if resume is None and status == "waiting_for_input":
        return run_view(conn, principal, run_id, checkpointer)

    if resume is not None:
        pending = pending_input(compiled_graph(checkpointer).get_state(_config(run_id))) or {}
        allowed = RESUME_ACTIONS.get(pending.get("kind"), ())
        if resume.get("action") not in allowed:
            raise WorkflowError(422, "invalid_resume_action",
                                f"This step accepts: {', '.join(allowed) or 'nothing'}.")

    storage.claim_lease(conn, principal, run_id)
    try:
        graph = compiled_graph(checkpointer)
        ctx = context_factory(run)
        config = _config(run_id, ctx)
        current = graph.get_state(config)
        if resume is not None:
            graph_input: Any = Command(resume=resume)
        elif not current.values:
            graph_input = {"item_id": run["item_id"], "options": run["options"], "round": 0,
                           "composites": [], "last_actions": []}
        else:
            graph_input = None
        if status != "running":
            storage.set_status(conn, principal, run_id, "running")
        started = clock()
        finished = 0
        buffered: list[tuple[str, str, dict]] = []

        def flush() -> None:
            # Events are written only between super-steps: a node running in a
            # worker thread may be using the same connection mid-transaction.
            while buffered:
                node_name, kind, data = buffered.pop(0)
                storage.append_event(conn, principal, run_id, node_name, kind, data)

        try:
            # "checkpoints" chunks mark the end of a super-step. Stopping only
            # there means parallel branches (researchers, review and grounding)
            # always finish together and are never cut off mid-step.
            for mode, chunk in graph.stream(graph_input, config, stream_mode=["updates", "checkpoints"]):
                if mode == "checkpoints":
                    flush()
                    if finished and (finished >= max_steps or clock() - started >= deadline_s):
                        break
                    continue
                for node, value in chunk.items():
                    if node == "__interrupt__":
                        payload = value[0].value if value else {}
                        payload = payload if isinstance(payload, dict) else {}
                        node_name, summary = INTERRUPT_EVENTS.get(
                            payload.get("kind"), ("run", "Waiting for your input."))
                        buffered.append((node_name, "waiting_for_input", {"summary": summary, **payload}))
                        continue
                    event = dict((value or {}).get("last_event") or {})
                    event.setdefault("summary", f"Finished {node}.")
                    buffered.append((node, "step", event))
                    finished += 1
            flush()
        except Exception as error:  # noqa: BLE001 - recorded and reported below
            flush()
            payload = _error_payload(error)
            parked = payload.get("code") in QUOTA_CODES
            if not isinstance(error, (WorkflowError, AgentStepError)):
                logger.exception("agent run %s step failed", run_id)
            storage.append_event(conn, principal, run_id, "run",
                                 "waiting_for_quota" if parked else "error",
                                 {"summary": ("Free AI quota is used up; the run will retry the step."
                                              if parked else payload["detail"]), **payload})
            storage.set_status(conn, principal, run_id,
                               "waiting_for_quota" if parked else "failed",
                               error=payload, bump_attempt=True)
            return run_view(conn, principal, run_id, checkpointer)

        state = graph.get_state(config)
        if pending_input(state) is not None:
            new_status = "waiting_for_input"
        elif not state.next:
            outcome = (state.values or {}).get("outcome") or {}
            new_status = "cancelled" if outcome.get("status") == "cancelled" else "ready_for_approval"
        else:
            new_status = "running"
        storage.set_status(conn, principal, run_id, new_status)
        return run_view(conn, principal, run_id, checkpointer)
    finally:
        storage.release_lease(conn, principal, run_id)


def cancel(conn, principal, run_id: str, *, checkpointer) -> dict:
    run = storage.get_run(conn, principal, run_id)
    if run["status"] not in storage.TERMINAL:
        storage.claim_lease(conn, principal, run_id)
        try:
            storage.set_status(conn, principal, run_id, "cancelled")
            storage.append_event(conn, principal, run_id, "run", "cancelled",
                                 {"summary": "You cancelled the run."})
        finally:
            storage.release_lease(conn, principal, run_id)
    return run_view(conn, principal, run_id, checkpointer)
