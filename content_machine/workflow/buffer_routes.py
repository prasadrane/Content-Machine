"""Local-only Buffer scheduling for approved exports.

The server loads the text itself from the approved, digest-checked export
(exports.export_version), so only the exact approved version can be sent.
Never available on hosted deployments: the Buffer key belongs to whoever runs
this machine, not to signed-in creators.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from content_machine.publishing import buffer
from content_machine.workflow import exports
from content_machine.workflow.access import _hosted_deployment, resolve_principal
from content_machine.workflow.errors import WorkflowError
from content_machine.workflow.http import get_workflow_connection
from content_machine.workflow.schema_types import PrincipalMode
from content_machine.workflow.schemas import Principal

router = APIRouter()


class BufferScheduleRequest(BaseModel):
    channel_ids: list[str] = Field(min_length=1, max_length=10)
    mode: Literal["queue", "scheduled"]
    due_at: datetime | None = None
    # Must echo the approval digest the user is looking at; a mismatch means
    # the approved text changed after the screen was loaded.
    artifact_digest: str


def _local_only(principal: Principal) -> None:
    if _hosted_deployment() or principal.mode != PrincipalMode.TRUSTED_LOCAL:
        raise WorkflowError(404, "buffer_unavailable", "Buffer scheduling is only available when running locally.")


def _client() -> buffer.BufferClient:
    if not buffer.configured():
        raise WorkflowError(409, "buffer_not_configured", str(buffer.BufferNotConfigured()))
    return buffer.BufferClient.from_env()


def _fail(error: buffer.BufferError) -> WorkflowError:
    return WorkflowError(error.status if error.status in (401, 409, 422, 429) else 502,
                         "buffer_failed", str(error))


@router.get("/buffer/channels")
def channels(principal: Principal = Depends(resolve_principal)):
    _local_only(principal)
    if not buffer.configured():
        return {"configured": False, "channels": [], "detail": str(buffer.BufferNotConfigured())}
    try:
        found = _client().channels()
    except buffer.BufferError as error:
        raise _fail(error) from None
    return {"configured": True, "channels": [c.as_json() for c in found]}


def _remember(conn, principal, item_id, version_id, channel, done) -> None:
    """Keep the Buffer post id so results can be pulled later; never fails a schedule."""
    try:
        from content_machine.feedback.storage import record_scheduled_post
        if done.get("post_id"):
            record_scheduled_post(conn, principal, item_id, version_id, channel_id=channel.id,
                                  service=channel.service, buffer_post_id=done["post_id"],
                                  due_at=done.get("due_at"))
    except Exception:  # noqa: BLE001 - scheduling already succeeded; results sync is optional
        pass


@router.post("/items/{item_id}/exports/{version_id}/buffer")
def schedule(
    item_id: str,
    version_id: str,
    payload: BufferScheduleRequest,
    principal: Principal = Depends(resolve_principal),
    conn: sqlite3.Connection = Depends(get_workflow_connection),
):
    _local_only(principal)
    client = _client()
    approved = exports.export_version(conn, principal, item_id, version_id)  # raises unless approved
    if payload.artifact_digest != approved.artifact_digest:
        raise WorkflowError(409, "buffer_stale_approval",
                            "The approved text changed. Reload the approved version before scheduling.")
    if len(approved.segments) != 1:
        raise WorkflowError(422, "buffer_multi_post_unsupported",
                            "Buffer scheduling supports single posts. Copy each post of a thread instead.")
    if payload.mode == "scheduled":
        try:
            buffer.utc_iso(payload.due_at)
        except ValueError as error:
            raise WorkflowError(422, "buffer_invalid_time", str(error)) from None
    try:
        known = {c.id: c for c in client.channels()}
    except buffer.BufferError as error:
        raise _fail(error) from None
    unknown = [cid for cid in payload.channel_ids if cid not in known]
    if unknown:
        raise WorkflowError(422, "buffer_unknown_channel", "One or more Buffer channels were not found. Reload channels.")
    results = []
    for cid in dict.fromkeys(payload.channel_ids):  # de-duplicate, keep order
        channel = known[cid]
        try:
            done = client.schedule(channel, approved.segments[0], payload.mode, payload.due_at)
            results.append({"channel_id": cid, "channel": channel.name, "service": channel.service,
                            "ok": True, **done})
            _remember(conn, principal, item_id, approved.version_id, channel, done)
        except buffer.BufferError as error:
            results.append({"channel_id": cid, "channel": channel.name, "service": channel.service,
                            "ok": False, "error": str(error)})
    return {"version_id": approved.version_id, "results": results}
