# Editorial agent runs

An agent run takes one workflow item from notes and sources to a draft that is
ready for your approval. The model plans, drafts and reviews; plain code decides
what happens next, enforces budgets and owns every write. A run never approves
or publishes: it stops at "ready for your approval", and the existing
exact-version approval stays the only consent point.

## The graph

```mermaid
flowchart TD
    P["plan: structured brief (angle, audience, key points, claims with support)"] --> G{"brief_gate: you approve, edit or cancel"}
    G -->|cancel| X((end))
    G --> D["draft: generate operation, saved as a new working version"]
    D --> R["review: Council review operation"]
    R --> C{"route: code policy"}
    C -->|revise| D
    C -->|stop| F["finish: ready for your approval"]
```

| Node | What it does | Model call | Writes |
| --- | --- | --- | --- |
| `plan` | Builds a `ContentBrief` from the frozen item version. Claims carry their expected support (`source`, `notes`, `experience`, `missing`). | Planner (writer model) | none |
| `brief_gate` | Pauses with `interrupt()` until you approve, edit or cancel. Skipped with `auto_approve_brief`. | none | none |
| `draft` | Runs a `generate` workflow operation with the brief (and, from round 2, the council's notes) as labelled guidance. Unsupported claims are passed as "do not state as fact". | Writer | saves the draft as a new version |
| `review` | Runs a `review` workflow operation (the existing Council). | Judges | review record |
| `route` | `policy.decide`: stop on the quality gate, the revision limit, a stall (gain below 0.1) or no actionable notes; otherwise revise. | none | none |
| `finish` | Records the outcome. | none | none |

Code: `content_machine/agent/` (`graph.py`, `policy.py`, `brief.py`, `runner.py`,
`storage.py`, `routes.py`). Tests: `tests/test_agent.py`.

## Why it is built this way

- **LangGraph orchestrates, nodes are plain functions.** The checkpointer, the
  `interrupt()` pause and resume, and (in phase 2) `Send` fan-out come from
  LangGraph. Node logic calls the existing model router directly, so free-tier
  failover and per-provider budgets are unchanged.
- **Every model call is a workflow operation.** Drafting and review go through
  `begin_operation`, so each call is frozen against an immutable version,
  metered by `ProviderExecution` and idempotent by request id
  (`agent:<run>:a<attempt>:<step>`). A retried step replays a completed
  operation instead of calling the model again.
- **One step per request.** `advance` runs at most `max_steps` finished nodes or
  40 seconds, then returns; LangGraph's checkpoint carries the state to the next
  call. A run of several minutes fits a 60-second serverless limit.
- **Writes only where no interrupt can re-run them.** LangGraph re-runs an
  interrupted node from its start, so the gate node has no side effects.
- **Leases.** A run's lease stops two requests from advancing it at once
  (`409 run_busy`).

## Statuses

| Status | Meaning | Next |
| --- | --- | --- |
| `running` | More steps to go | `advance` |
| `waiting_for_input` | Paused at the brief | `resume` with approve, edit or cancel |
| `waiting_for_quota` | A free-tier quota error; the step will be retried with fresh request ids | `advance` later |
| `failed` | A step failed; the message is user-safe, your saved draft is untouched | `advance` with `retry: true`, or start a new run |
| `ready_for_approval` | Done; approve the draft in the Approve stage | none |
| `cancelled` | Stopped by you | none |

## API

All under `/api/workflow/agent`, with the workflow principal and error envelope.

| Method and path | Body | Result |
| --- | --- | --- |
| `POST /items/{item_id}/runs` | `{"auto_approve_brief": false, "max_revisions": 2}` | 201, run view |
| `GET /items/{item_id}/runs` | | your runs for the item |
| `GET /runs/{run_id}` | | run view |
| `POST /runs/{run_id}/advance` | `{"max_steps": 1, "retry": false}` | run view |
| `POST /runs/{run_id}/resume` | `{"action": "approve" \| "edit" \| "cancel", "brief": {...}, "max_steps": 1}` | run view |
| `POST /runs/{run_id}/cancel` | | run view |

A run view holds the run record, the brief, the review composites, the outcome,
any pending input and the timeline (`events`: one entry per finished node with a
plain-language summary, provider attempts and scores).

## Limits today

- Local mode only. Hosted deployments return `503 agent_unavailable_hosted`
  until a Postgres checkpointer is wired; checkpoints live in
  `CONTENT_MACHINE_HOME/agent_checkpoints.sqlite`.
- The plan step is not an operation, so a retried plan calls the model again.
- No research tools, grounding critic or parallel fan-out yet; those are phase 2
  of the redesign plan.
