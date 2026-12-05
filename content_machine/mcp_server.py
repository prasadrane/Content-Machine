"""Content Machine as an MCP server, so any MCP client can drive the agent.

Claude Desktop, Claude Code or another MCP client can list your content, start
an agent run, answer its pauses (brief approval, questions about unsupported
claims), read the step timeline and record results. It talks to the local
Content Machine API (``python -m content_machine serve``) over HTTP on the
loopback address, with the same local-only access as the web UI.

Deliberately missing: approving, exporting and scheduling. Those stay with the
person in the UI, so a model driving this server can draft and research but
can never consent to or publish anything.

Run: ``python -m content_machine mcp`` (stdio). Example Claude Desktop entry::

    {"mcpServers": {"content-machine": {"command": "python",
      "args": ["-m", "content_machine", "mcp", "--api", "http://127.0.0.1:8080"]}}}
"""
from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import httpx

DEFAULT_API = "http://127.0.0.1:8080"
TERMINAL = {"ready_for_approval", "failed", "cancelled", "waiting_for_quota", "waiting_for_input"}
MAX_ADVANCES = 30

INSTRUCTIONS = (
    "Content Machine drafts technical posts grounded in the author's own notes and sources. "
    "Use run_agent to start a run on an item; it stops when it needs the author (brief approval or "
    "questions about claims nothing supports). Show the author the brief or questions and pass their "
    "answers to continue_run. Never invent answers for the author. Approving and publishing are not "
    "available here: the author does that in the Content Machine app."
)


def _summary(view: dict) -> dict:
    """A compact, model-friendly view of an agent run."""
    run = view.get("run", {})
    pending = view.get("pending_input") or {}
    return {
        "run_id": run.get("run_id"),
        "item_id": run.get("item_id"),
        "status": run.get("status"),
        "error": (run.get("error") or {}).get("detail"),
        "brief": view.get("brief"),
        "waiting_for": pending.get("kind"),
        "questions": [{"index": q["index"], "claim": q["claim"], "question": q.get("question")}
                      for q in pending.get("questions", [])],
        "evidence": [{"claim": e["claim"], "status": e["status"],
                      "quote": (e.get("evidence") or {}).get("quote")} for e in view.get("evidence", [])],
        "council_scores": view.get("composites", []),
        "outcome": view.get("outcome"),
        "timeline": [f"{e['node']}: {e['data'].get('summary', '')}" for e in view.get("events", [])],
    }


def build_server(client_factory: Callable[[], httpx.AsyncClient] | None = None, *, api: str = DEFAULT_API):
    """Create the FastMCP server. ``client_factory`` is a test seam."""
    from mcp.server.fastmcp import FastMCP

    def make_client() -> httpx.AsyncClient:
        if client_factory is not None:
            return client_factory()
        return httpx.AsyncClient(base_url=api, timeout=90.0, trust_env=False)

    async def call(method: str, path: str, *, json: Any = None, idempotent: bool = False) -> Any:
        headers = {"Idempotency-Key": f"mcp-{uuid.uuid4().hex}"} if idempotent else {}
        try:
            async with make_client() as client:
                response = await client.request(method, path, json=json, headers=headers)
        except httpx.ConnectError:
            raise RuntimeError("Content Machine is not running at " f"{api}. Start it with "
                               "`python -m content_machine serve`, then try again.") from None
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail")
            except ValueError:
                detail = None
            raise RuntimeError(detail or f"Content Machine returned HTTP {response.status_code}")
        return response.json()

    async def drive(view: dict) -> dict:
        for _ in range(MAX_ADVANCES):
            if view["run"]["status"] in TERMINAL:
                break
            view = await call("POST", f"/api/workflow/agent/runs/{view['run']['run_id']}/advance",
                              json={"max_steps": 20})
        summary = _summary(view)
        if summary["status"] == "ready_for_approval":
            item = (await call("GET", f"/api/workflow/items/{summary['item_id']}"))["item"]
            summary["draft"] = item["artifact"]["segments"]
            summary["next"] = "Ask the author to review and approve it in the Content Machine app."
        return summary

    server = FastMCP("content-machine", instructions=INSTRUCTIONS)

    @server.tool()
    async def list_content() -> list[dict]:
        """List the author's content items (id, title, platform, format, stage)."""
        items = (await call("GET", "/api/workflow/items"))["items"]
        return [{k: item.get(k) for k in ("item_id", "title", "destination", "format", "stage")} for item in items]

    @server.tool()
    async def create_content(title: str, destination: str, format: str, notes: str = "",
                             experience: str | None = None, sources: list[dict] | None = None) -> dict:
        """Create an item from the author's own notes. destination/format pairs include
        linkedin/linkedin_post and x/x_thread. experience is what the author did or saw first-hand.
        Each source is {title, url, excerpt}; excerpts are the only source text the agent can cite."""
        created = (await call("POST", "/api/workflow/items", idempotent=True,
                              json={"title": title, "destination": destination, "format": format}))["item"]
        context = {"notes": notes, "experience": experience or None, "interpretation": None, "preference_snapshot_id": None,
                   "sources": [{"source_id": f"mcp{i}", "url": s["url"], "title": s.get("title") or s["url"],
                                "excerpt": s.get("excerpt", ""), "fetched_at": _now()}
                               for i, s in enumerate(sources or [])]}
        saved = await call("PATCH", f"/api/workflow/items/{created['item_id']}", idempotent=True,
                           json={"expected_revision": created["working_revision"], "context": context})
        item = saved["item"]
        return {k: item.get(k) for k in ("item_id", "title", "destination", "format", "stage")}

    @server.tool()
    async def run_agent(item_id: str, auto_approve_brief: bool = False, ask_author: bool = True) -> dict:
        """Start the editorial agent on an item and run it until it finishes or needs the author."""
        view = await call("POST", f"/api/workflow/agent/items/{item_id}/runs",
                          json={"auto_approve_brief": auto_approve_brief, "ask_author": ask_author})
        return await drive(view)

    @server.tool()
    async def continue_run(run_id: str, action: str | None = None, answers: dict[str, str] | None = None,
                           brief: dict | None = None) -> dict:
        """Continue a run. At a brief pause use action approve, edit (with brief) or cancel; at questions use
        answer (answers maps question index to the author's own words) or skip. With no action, retry a run
        that stopped on quota or an error."""
        if action is None:
            view = await call("POST", f"/api/workflow/agent/runs/{run_id}/advance",
                              json={"max_steps": 20, "retry": True})
        else:
            body: dict[str, Any] = {"action": action, "max_steps": 20}
            if answers is not None:
                body["answers"] = {str(k): v for k, v in answers.items()}
            if brief is not None:
                body["brief"] = brief
            view = await call("POST", f"/api/workflow/agent/runs/{run_id}/resume", json=body)
        return await drive(view)

    @server.tool()
    async def get_run(run_id: str) -> dict:
        """Read an agent run: status, brief, evidence, scores and the step-by-step timeline."""
        return _summary(await call("GET", f"/api/workflow/agent/runs/{run_id}"))

    @server.tool()
    async def add_results(item_id: str, metrics: dict[str, float]) -> dict:
        """Record a published post's results the author reported (impressions, reactions, comments,
        reposts, inbound_messages...). Only record numbers the author gave you."""
        return (await call("POST", f"/api/workflow/feedback/items/{item_id}/metrics",
                           json={"metrics": metrics}))["results"]

    @server.tool()
    async def results_summary() -> dict:
        """Best and worst posts by engagement and how much the author edits the agent's drafts."""
        data = await call("GET", "/api/workflow/feedback/summary")
        return {k: data.get(k) for k in ("top", "bottom", "posts_with_results", "mean_edit_similarity",
                                         "agent_posts_approved")}

    return server


def _now() -> str:
    from content_machine.workflow.schemas import utc_timestamp
    return utc_timestamp()


def main(api: str = DEFAULT_API) -> None:
    build_server(api=api).run("stdio")
