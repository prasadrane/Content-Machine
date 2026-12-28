"""HTTP endpoints for agent runs, under /api/workflow/agent.

They sit under the workflow prefix so they share the workflow principal,
storage, error envelope and hosted boundary. Hosted deployments use Postgres
and a shared daily limit (see ``hosted.py``) and return 503 until switched on.
"""
from __future__ import annotations

import sqlite3
import time
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from content_machine.agent import hosted, runner, storage
from content_machine.agent.brief import BriefValidationError, validate_brief
from content_machine.agent.graph import AgentContext
from content_machine.agent.policy import DEFAULT_MAX_REVISIONS
from content_machine.workflow.access import _hosted_deployment, resolve_principal
from content_machine.workflow.errors import WorkflowError
from content_machine.workflow.http import get_workflow_connection
from content_machine.workflow.items import get_item
from content_machine.workflow.provider_execution import OVERALL_DEADLINE_S, ProviderExecution
from content_machine.workflow.runtime import get_agent_planner, get_agent_provider, get_agent_reviewer, get_provider
from content_machine.workflow.schemas import Principal

router = APIRouter(prefix="/api/workflow/agent", tags=["agent"])


class RunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    auto_approve_brief: bool = False
    ask_author: bool = True
    max_revisions: int = Field(default=DEFAULT_MAX_REVISIONS, ge=0, le=3)


class AdvanceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_steps: int = Field(default=1, ge=1, le=runner.MAX_STEPS)
    retry: bool = False


class ResumeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "edit", "cancel", "answer", "skip"]
    brief: dict | None = None
    answers: dict[str, str] | None = None
    max_steps: int = Field(default=1, ge=1, le=runner.MAX_STEPS)


def _available(request: Request) -> bool:
    state = request.app.state
    return (hasattr(state, "agent_checkpointer") or not _hosted_deployment()
            or callable(getattr(state, "agent_checkpointer_factory", None)))


def local_checkpointer(request: Request):
    """The injected or local-file store, for features that never run hosted."""
    return getattr(request.app.state, "agent_checkpointer", None) or runner.default_checkpointer()


def get_checkpointer(request: Request, principal: Principal = Depends(resolve_principal)):
    """The run state store: injected, per request on hosted, or the local file."""
    if not _available(request):
        raise WorkflowError(503, "agent_unavailable_hosted",
                            "Agent runs are not switched on here. Draft and review still work.")
    if hasattr(request.app.state, "agent_checkpointer"):
        yield request.app.state.agent_checkpointer
    elif not _hosted_deployment():
        yield runner.default_checkpointer()
    else:
        saver = request.app.state.agent_checkpointer_factory()
        try:
            yield saver
        finally:
            saver.conn.close()


def _gate() -> float:
    try:
        from content_machine.config import load_config
        return float(load_config().thresholds.council_min_score_raw)
    except Exception:  # noqa: BLE001 - a missing config must not block runs
        return 9.0


def _context_factory(request: Request, principal: Principal, conn):
    # Hosted steps share one deadline, so calls made in turn still fit the host limit.
    deadline = time.monotonic() + OVERALL_DEADLINE_S if _hosted_deployment() else None

    def execution(operation_id: str) -> ProviderExecution:
        value = ProviderExecution.for_request(request, principal, operation_id)
        if deadline is not None:
            value.deadline = min(value.deadline, deadline)
        return value

    def make(run: dict) -> AgentContext:
        return AgentContext(
            conn=conn, principal=principal, run_id=run["run_id"], attempt=int(run["attempt"]),
            planner=get_agent_planner(request.app),
            generator=get_provider(request.app, "generate"),
            reviewer=get_agent_reviewer(request.app),
            researcher=get_agent_provider(request.app, "research"),
            grounder=get_agent_provider(request.app, "ground"),
            execution_factory=execution,
            gate=_gate(),
            concurrency=hosted.CONCURRENCY if _hosted_deployment() else None,
        )
    return make


@router.get("/status")
def agent_status(request: Request, principal: Principal = Depends(resolve_principal),
                 conn: sqlite3.Connection = Depends(get_workflow_connection)):
    """Whether runs are offered here and how many the whole site has left today."""
    available = _available(request)
    if not (available and _hosted_deployment()):
        return {"available": available, "daily_runs": None, "runs_left": None}
    limit = hosted.daily_runs()
    used = storage.runs_since(conn, datetime.now(timezone.utc).date().isoformat())
    return {"available": True, "daily_runs": limit, "runs_left": max(0, limit - used)}


@router.post("/items/{item_id}/runs")
def create_run(item_id: str, payload: RunCreate, checkpointer=Depends(get_checkpointer),
               principal: Principal = Depends(resolve_principal),
               conn: sqlite3.Connection = Depends(get_workflow_connection)):
    item = get_item(conn, principal, item_id)  # 404 unless owned
    options, limit = payload.model_dump(), None
    if _hosted_deployment():
        hosted.require_material(item.context)
        options, limit = hosted.trim_options(options), hosted.daily_runs()
        hosted.purge_expired(conn, checkpointer)
    run = storage.create_run(conn, principal, item_id, options, daily_limit=limit)
    return JSONResponse(status_code=201,
                        content=runner.run_view(conn, principal, run["run_id"], checkpointer))


@router.get("/items/{item_id}/runs")
def list_item_runs(item_id: str, checkpointer=Depends(get_checkpointer), principal: Principal = Depends(resolve_principal),
                   conn: sqlite3.Connection = Depends(get_workflow_connection)):
    get_item(conn, principal, item_id)
    return {"runs": storage.list_runs(conn, principal, item_id)}


@router.get("/runs/{run_id}")
def get_run(run_id: str, checkpointer=Depends(get_checkpointer), principal: Principal = Depends(resolve_principal),
            conn: sqlite3.Connection = Depends(get_workflow_connection)):
    return runner.run_view(conn, principal, run_id, checkpointer)


@router.post("/runs/{run_id}/advance")
def advance_run(run_id: str, payload: AdvanceRequest, request: Request,
                checkpointer=Depends(get_checkpointer),
                principal: Principal = Depends(resolve_principal),
                conn: sqlite3.Connection = Depends(get_workflow_connection)):
    return runner.advance(conn, principal, run_id, checkpointer=checkpointer,
                          context_factory=_context_factory(request, principal, conn),
                          max_steps=payload.max_steps, retry=payload.retry)


@router.post("/runs/{run_id}/resume")
def resume_run(run_id: str, payload: ResumeRequest, request: Request,
               checkpointer=Depends(get_checkpointer),
               principal: Principal = Depends(resolve_principal),
               conn: sqlite3.Connection = Depends(get_workflow_connection)):
    answer: dict = {"action": payload.action}
    if payload.action == "answer":
        answers = payload.answers or {}
        if len(answers) > 10 or any(len(key) > 3 or len(value) > 5000 for key, value in answers.items()):
            raise WorkflowError(422, "invalid_request", "Too many or too long answers")
        answer["answers"] = answers
    if payload.action == "edit":
        if payload.brief is None:
            raise WorkflowError(422, "invalid_request", "An edited brief is required")
        try:
            answer["brief"] = validate_brief(payload.brief)
        except BriefValidationError as error:
            raise WorkflowError(422, "invalid_brief", "The edited brief is incomplete or invalid.") from error
    return runner.advance(conn, principal, run_id, checkpointer=checkpointer,
                          context_factory=_context_factory(request, principal, conn),
                          max_steps=payload.max_steps, resume=answer)


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: str, checkpointer=Depends(get_checkpointer), principal: Principal = Depends(resolve_principal),
               conn: sqlite3.Connection = Depends(get_workflow_connection)):
    return runner.cancel(conn, principal, run_id, checkpointer=checkpointer)
