"""Feedback endpoints under /api/workflow/feedback (workflow principal and storage)."""
from __future__ import annotations

import sqlite3
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from content_machine.feedback import performance, storage, vision
from content_machine.workflow.access import _hosted_deployment, resolve_principal
from content_machine.workflow.errors import WorkflowError
from content_machine.workflow.http import get_workflow_connection
from content_machine.workflow.items import get_item, list_items
from content_machine.workflow.schemas import Principal

def _local_only() -> None:
    # Hosted Postgres storage for feedback is not wired yet; fail clearly, not halfway.
    if _hosted_deployment():
        raise WorkflowError(503, "feedback_unavailable_hosted",
                            "Results and feedback are available in local mode for now.")


router = APIRouter(prefix="/api/workflow/feedback", tags=["feedback"], dependencies=[Depends(_local_only)])
MANUAL_METRICS = tuple(m for m in storage.METRICS if m not in ("rating", "edit_similarity"))


class RatingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: Literal["brief", "draft", "post"]
    value: Literal[1, -1]
    note: str | None = Field(default=None, max_length=1000)


class MetricsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metrics: dict[str, float] = Field(min_length=1, max_length=20)
    source: Literal["manual", "outcome"] = "manual"
    note: str | None = Field(default=None, max_length=1000)


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    values: dict[str, float | None] = Field(min_length=1, max_length=20)


def _vision(request: Request):
    return getattr(request.app.state, "feedback_vision", None) or vision.extract


def _view(conn, principal, item_id: str) -> dict:
    events = storage.list_events(conn, principal, item_id)
    return {"events": events, "results": performance.item_results(events)}


@router.get("/items/{item_id}")
def item_feedback(item_id: str, principal: Principal = Depends(resolve_principal),
                  conn: sqlite3.Connection = Depends(get_workflow_connection)):
    get_item(conn, principal, item_id)
    return _view(conn, principal, item_id)


@router.post("/items/{item_id}/rating")
def rate(item_id: str, payload: RatingRequest, principal: Principal = Depends(resolve_principal),
         conn: sqlite3.Connection = Depends(get_workflow_connection)):
    get_item(conn, principal, item_id)
    storage.record(conn, principal, item_id, source="rating", metric="rating", value=payload.value,
                   confirmed=True, target=payload.target, note=payload.note)
    return _view(conn, principal, item_id)


@router.post("/items/{item_id}/metrics")
def add_metrics(item_id: str, payload: MetricsRequest, principal: Principal = Depends(resolve_principal),
                conn: sqlite3.Connection = Depends(get_workflow_connection)):
    get_item(conn, principal, item_id)
    unknown = [name for name in payload.metrics if name not in MANUAL_METRICS]
    if unknown or any(value < 0 for value in payload.metrics.values()):
        raise WorkflowError(422, "invalid_feedback", f"Unknown or negative metrics: {', '.join(unknown) or 'value'}")
    for name, value in payload.metrics.items():
        storage.record(conn, principal, item_id, source=payload.source, metric=name, value=value,
                       confirmed=True, note=payload.note)
    return _view(conn, principal, item_id)


@router.post("/items/{item_id}/screenshot")
async def read_screenshot(item_id: str, request: Request, file: UploadFile = File(...),
                          principal: Principal = Depends(resolve_principal),
                          conn: sqlite3.Connection = Depends(get_workflow_connection)):
    get_item(conn, principal, item_id)
    image = await file.read(vision.MAX_IMAGE_BYTES + 1)
    try:
        extraction = _vision(request)(image, file.content_type or "")
    except ValueError as error:
        raise WorkflowError(422, "invalid_screenshot", str(error)) from error
    except vision.VisionUnavailable as error:
        raise WorkflowError(503, "vision_unavailable", str(error)) from error
    batch_id = f"shot_{uuid.uuid4().hex}"
    for reading in extraction["readings"]:
        storage.record(conn, principal, item_id, source="screenshot", metric=reading["metric"],
                       value=reading["value"], confirmed=False, confidence=reading["confidence"],
                       batch_id=batch_id, note=storage.as_note({"platform": extraction["platform"],
                                                                "post_excerpt": extraction["post_excerpt"]}))
    return {"batch_id": batch_id, "platform": extraction["platform"], "post_excerpt": extraction["post_excerpt"],
            "readings": storage.batch_events(conn, principal, batch_id)}


@router.post("/batches/{batch_id}/confirm")
def confirm(batch_id: str, payload: ConfirmRequest, principal: Principal = Depends(resolve_principal),
            conn: sqlite3.Connection = Depends(get_workflow_connection)):
    if any(value is not None and value < 0 for value in payload.values.values()):
        raise WorkflowError(422, "invalid_feedback", "Values cannot be negative")
    events = storage.confirm_batch(conn, principal, batch_id, payload.values)
    item_id = events[0]["item_id"] if events else None
    return {"confirmed": events, **(_view(conn, principal, item_id) if item_id else {})}


@router.post("/items/{item_id}/buffer-sync")
def buffer_sync(item_id: str, principal: Principal = Depends(resolve_principal),
                conn: sqlite3.Connection = Depends(get_workflow_connection)):
    """Pull Buffer's metrics for this item's scheduled posts into confirmed results."""
    from content_machine.publishing import buffer

    get_item(conn, principal, item_id)
    posts = storage.scheduled_posts(conn, principal, item_id)
    if not posts:
        raise WorkflowError(409, "nothing_scheduled", "Schedule this post with Buffer first, then pull its results.")
    if not buffer.configured():
        raise WorkflowError(409, "buffer_not_configured", str(buffer.BufferNotConfigured()))
    client = buffer.BufferClient.from_env()
    pulled = []
    for post in posts:
        try:
            data = buffer.post_metrics(client, post["buffer_post_id"])
        except buffer.BufferError as error:
            pulled.append({"channel_id": post["channel_id"], "ok": False, "error": str(error)})
            continue
        batch = f"buffer:{post['buffer_post_id']}:{data['updated_at'] or 'none'}"
        fresh = bool(data["metrics"]) and not storage.has_batch(conn, principal, batch)
        if fresh:
            for name, value in data["metrics"].items():
                storage.record(conn, principal, item_id, source="buffer", metric=name, value=value,
                               confirmed=True, version_id=post["version_id"], batch_id=batch,
                               note=storage.as_note({"service": post["service"]}))
        pulled.append({"channel_id": post["channel_id"], "service": post["service"], "ok": True,
                       "metrics": data["metrics"], "updated_at": data["updated_at"], "new": fresh})
    return {"pulled": pulled, **_view(conn, principal, item_id)}


@router.get("/summary")
def summary(request: Request, principal: Principal = Depends(resolve_principal),
            conn: sqlite3.Connection = Depends(get_workflow_connection)):
    items = list_items(conn, principal)
    titles = {item.item_id: item.title for item in items}
    angles, similarities = _agent_signals(request, conn, principal, items)
    data = performance.summary(conn, principal, titles=titles, angles=angles)
    by_id = {entry["item_id"]: entry for entry in data["items"]}
    for item_id, similarity in similarities.items():
        entry = by_id.setdefault(item_id, {"item_id": item_id, "title": titles.get(item_id),
                                           "angle": angles.get(item_id), "results": {}})
        entry["results"]["edit_similarity"] = similarity
    data["items"] = list(by_id.values())
    values = list(similarities.values())
    data["mean_edit_similarity"] = round(sum(values) / len(values), 3) if values else None
    data["agent_posts_approved"] = len(values)
    return data


def _agent_signals(request, conn, principal, items) -> tuple[dict[str, str], dict[str, float]]:
    """Per item: the latest agent brief's angle, and how much you edited the agent's
    final draft before approving it (1.0 = approved unchanged)."""
    try:
        from content_machine.agent import runner
        from content_machine.agent import storage as agent_storage
        from content_machine.agent.routes import local_checkpointer
        from content_machine.workflow.approvals import get_approval
        from content_machine.workflow.versions import get_version
        checkpointer = local_checkpointer(request)
    except WorkflowError:
        return {}, {}
    angles: dict[str, str] = {}
    similarities: dict[str, float] = {}
    for item in items:
        runs = [r for r in agent_storage.list_runs(conn, principal, item.item_id)
                if r["status"] == "ready_for_approval"]
        if not runs:
            continue
        values = runner.compiled_graph(checkpointer).get_state(runner._config(runs[0]["run_id"])).values or {}
        if (values.get("brief") or {}).get("angle"):
            angles[item.item_id] = values["brief"]["angle"]
        if item.active_approval_id and values.get("draft_segments"):
            approval = get_approval(conn, principal, item.active_approval_id, item.item_id)
            approved = get_version(conn, principal, approval.version_id, item_id=item.item_id)
            similarities[item.item_id] = performance.edit_similarity(
                values["draft_segments"], list(approved.artifact.segments))
    return angles, similarities
