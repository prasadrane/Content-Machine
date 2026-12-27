"""HTTP endpoints for agent runs, under /api/workflow/agent.

They sit under the workflow prefix so they share the workflow principal,
storage, error envelope and hosted boundary. Hosted deployments return 503
until a Postgres checkpointer is wired (a later phase); runs are local-first.
"""
from __future__ import annotations

import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from content_machine.agent import runner, storage
from content_machine.agent.brief import BriefValidationError, validate_brief
from content_machine.agent.graph import AgentContext
from content_machine.agent.policy import DEFAULT_MAX_REVISIONS
from content_machine.workflow.access import _hosted_deployment, resolve_principal
from content_machine.workflow.errors import WorkflowError
from content_machine.workflow.http import get_workflow_connection
from content_machine.workflow.items import get_item
from content_machine.workflow.provider_execution import ProviderExecution
from content_machine.workflow.runtime import get_agent_planner, get_agent_provider, get_provider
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


def _checkpointer(request: Request):
    if hasattr(request.app.state, "agent_checkpointer"):
        return request.app.state.agent_checkpointer
    if _hosted_deployment():
        raise WorkflowError(503, "agent_unavailable_hosted",
                            "Agent runs are available in local mode for now. Draft and review still work here.")
    return runner.default_checkpointer()


def _gate() -> float:
    try:
        from content_machine.config import load_config
        return float(load_config().thresholds.council_min_score_raw)
    except Exception:  # noqa: BLE001 - a missing config must not block runs
        return 9.0


def _context_factory(request: Request, principal: Principal, conn):
    def make(run: dict) -> AgentContext:
        return AgentContext(
            conn=conn, principal=principal, run_id=run["run_id"], attempt=int(run["attempt"]),
            planner=get_agent_planner(request.app),
            generator=get_provider(request.app, "generate"),
            reviewer=get_provider(request.app, "review"),
            researcher=get_agent_provider(request.app, "research"),
            grounder=get_agent_provider(request.app, "ground"),
            execution_factory=lambda operation_id: ProviderExecution.for_request(
                request, principal, operation_id),
            gate=_gate(),
        )
    return make


@router.post("/items/{item_id}/runs")
def create_run(item_id: str, payload: RunCreate, request: Request,
               principal: Principal = Depends(resolve_principal),
               conn: sqlite3.Connection = Depends(get_workflow_connection)):
    checkpointer = _checkpointer(request)
    get_item(conn, principal, item_id)  # 404 unless owned
    run = storage.create_run(conn, principal, item_id, payload.model_dump())
    return JSONResponse(status_code=201,
                        content=runner.run_view(conn, principal, run["run_id"], checkpointer))


@router.get("/items/{item_id}/runs")
def list_item_runs(item_id: str, request: Request, principal: Principal = Depends(resolve_principal),
                   conn: sqlite3.Connection = Depends(get_workflow_connection)):
    _checkpointer(request)  # 503 on hosted storage, which has no agent tables
    get_item(conn, principal, item_id)
    return {"runs": storage.list_runs(conn, principal, item_id)}


@router.get("/runs/{run_id}")
def get_run(run_id: str, request: Request, principal: Principal = Depends(resolve_principal),
            conn: sqlite3.Connection = Depends(get_workflow_connection)):
    return runner.run_view(conn, principal, run_id, _checkpointer(request))


@router.post("/runs/{run_id}/advance")
def advance_run(run_id: str, payload: AdvanceRequest, request: Request,
                principal: Principal = Depends(resolve_principal),
                conn: sqlite3.Connection = Depends(get_workflow_connection)):
    return runner.advance(conn, principal, run_id, checkpointer=_checkpointer(request),
                          context_factory=_context_factory(request, principal, conn),
                          max_steps=payload.max_steps, retry=payload.retry)


@router.post("/runs/{run_id}/resume")
def resume_run(run_id: str, payload: ResumeRequest, request: Request,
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
    return runner.advance(conn, principal, run_id, checkpointer=_checkpointer(request),
                          context_factory=_context_factory(request, principal, conn),
                          max_steps=payload.max_steps, resume=answer)


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: str, request: Request, principal: Principal = Depends(resolve_principal),
               conn: sqlite3.Connection = Depends(get_workflow_connection)):
    return runner.cancel(conn, principal, run_id, checkpointer=_checkpointer(request))
