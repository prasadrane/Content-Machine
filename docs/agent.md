# Editorial agent runs

An agent run takes one workflow item from notes and sources to a draft that is
ready for your approval. The model plans, drafts and reviews; plain code decides
what happens next, enforces budgets and owns every write. A run never approves
or publishes: it stops at "ready for your approval", and the existing
exact-version approval stays the only consent point.

## The graph

```mermaid
flowchart TD
    P["plan: structured brief (angle, audience, key points, claims with expected support)"] --> G{"brief_gate: you approve, edit or cancel"}
    G -->|cancel| X((end))
    G -->|one Send per claim| RC["research_claim x N, in parallel: search your material, quote verbatim"]
    RC --> A{"author_gate: answer questions for claims nothing supports"}
    A --> D["draft: generate operation with brief + verified evidence, saved as a new version"]
    D --> R["review: Council review operation"]
    D --> GR["ground: grounding critic maps draft claims to evidence ids"]
    R --> C{"route: code policy"}
    GR --> C
    C -->|revise| D
    C -->|stop| F["finish: ready for your approval"]
```

| Node | What it does | Model call | Writes |
| --- | --- | --- | --- |
| `plan` | Builds a `ContentBrief` from the frozen item version and splits the item's material into addressable passages. | Planner (writer model) | none |
| `brief_gate` | Pauses with `interrupt()` until you approve, edit or cancel. Skipped with `auto_approve_brief`. | none | none |
| `research_claim` | One researcher per brief claim (up to 6), fanned out with `Send` and run in parallel (at most 3 at once for free-tier limits). A bounded tool loop: the deterministic `search_material` tool ranks passages, the model may search again once, then must quote a passage verbatim or say "unsupported". Code verifies the quote is in the cited passage. | Researcher (scanner model), at most 2 calls | none |
| `author_gate` | For claims nothing supports, asks you up to 3 questions. Your answers become evidence; blank answers drop the claim. Skipped with `ask_author: false`. | none | none |
| `draft` | Runs a `generate` workflow operation with the brief, the verified evidence (as numbered quotes) and, from round 2, revision requests. Unsupported claims are listed as "do not state as fact". | Writer | saves the draft as a new version |
| `review` | Runs a `review` workflow operation (the existing Council). Runs in parallel with `ground`. | Judges | review record |
| `ground` | Grounding critic: the model lists the draft's factual claims and the evidence ids behind each; code accepts only ids that exist. Reports a grounded-claim rate. | Critic (scanner model) | none |
| `route` | `policy.decide`: unsupported draft claims force a revision even if the gate passed; otherwise stop on the gate, the revision limit, a stall (gain below 0.1) or no actionable notes. | none | none |
| `finish` | Keeps the best draft (fewest unsupported claims, then the highest score, then the latest) and records its outcome. If you edited the draft during the run, your text stays. | none | saves the earlier draft again when it was better |

Code: `content_machine/agent/` (`graph.py`, `policy.py`, `brief.py`, `material.py`,
`research.py`, `grounding.py`, `runner.py`, `storage.py`, `routes.py`). Tests: `tests/test_agent.py`.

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
- **Tool calling through structured output.** The researcher returns one typed
  action per turn (search, answer, unsupported), so the loop works on every free
  provider without native function calling, and code owns the tool and the budget.
- **Parallel nodes never touch the database.** Researchers and the grounding
  critic read state and call providers; the runner writes timeline events only
  between super-steps, and stops a request only at a super-step boundary so
  parallel branches always finish together.
- **Writes only where no interrupt can re-run them.** LangGraph re-runs an
  interrupted node from its start, so the gate node has no side effects.
- **Leases.** A run's lease stops two requests from advancing it at once
  (`409 run_busy`).

## Statuses

| Status | Meaning | Next |
| --- | --- | --- |
| `running` | More steps to go | `advance` |
| `waiting_for_input` | Paused at the brief or at questions for you | `resume` with approve, edit or cancel (brief), or answer or skip (questions) |
| `waiting_for_quota` | Every free provider is rate-limited (`ai_rate_limited`) or a guest budget is used up; the step will be retried with fresh request ids | `advance` later; the UI retries on its own with backoff (30 s doubling, capped at 5 min) while the item is open |
| `failed` | A step failed; the message is user-safe, your saved draft is untouched | `advance` with `retry: true`, or start a new run |
| `ready_for_approval` | Done; approve the draft in the Approve stage | none |
| `cancelled` | Stopped by you | none |

## When a run fails

A failed or parked run carries `error.code` and a plain-language `error.detail`
that names the fix and never includes a key. `router/diagnose.py` builds them
from the router's per-route failures, reading only route names and HTTP status
codes:

| Code | Cause | Status |
| --- | --- | --- |
| `ai_not_configured` | No provider is configured | `failed` |
| `ai_key_rejected` | A provider answered 401 or 403; the detail names its env vars (for example `GROQ_API_KEY`) | `failed` |
| `ai_rate_limited` | Every route answered 429 | `waiting_for_quota` |
| `ai_unreachable` | Network errors or timeouts on every route | `failed` |
| `ai_all_failed` | Providers answered, but nothing usable came back | `failed` |

`python -m content_machine doctor --check-keys` makes one tiny call per
configured free provider and reports each as works, rejected, rate-limited,
model not found or unreachable, so a bad key shows up before the first run.

## API

All under `/api/workflow/agent`, with the workflow principal and error envelope.

| Method and path | Body | Result |
| --- | --- | --- |
| `POST /items/{item_id}/runs` | `{"auto_approve_brief": false, "ask_author": true, "max_revisions": 2}` | 201, run view |
| `GET /items/{item_id}/runs` | | your runs for the item |
| `GET /runs/{run_id}` | | run view |
| `POST /runs/{run_id}/advance` | `{"max_steps": 1, "retry": false}` | run view |
| `POST /runs/{run_id}/resume` | `{"action": "approve" \| "edit" \| "cancel" \| "answer" \| "skip", "brief": {...}, "answers": {"0": "..."}, "max_steps": 1}` | run view |
| `POST /runs/{run_id}/cancel` | | run view |
| `GET /status` | | whether runs are offered here and, when hosted, the shared runs left today |

A run view holds the run record, the brief, the researched evidence, the latest
grounding report, the review composites, the outcome,
any pending input and the timeline (`events`: one entry per finished node with a
plain-language summary, provider attempts and scores).

## On the hosted site

Runs are off until an operator installs the tables and sets
`CONTENT_MACHINE_AGENT_HOSTED=1` (see [deployment.md](deployment.md)). The graph is
the same; `agent/hosted.py` holds what differs:

| | Local | Hosted |
| --- | --- | --- |
| Run state | SQLite file | Postgres, schema `agent` |
| Runs a day | Unlimited | 3 for the whole site (`CONTENT_MACHINE_AGENT_DAILY_RUNS`), no limit per visitor |
| Claims researched | 6 | 4; the rest are listed as "do not state as fact" |
| Revisions | up to 2 by default | 1 |
| Material needed to start | any notes, source or draft | 40 words of notes, experience or source text |
| Parallel steps | up to 3 | one at a time, sharing one 50-second deadline per request |

A hosted run makes at most 21 model calls, plus any retried steps. Runs untouched
for 7 days are deleted with their saved progress when someone starts a new run;
the drafts they saved stay in the workspace.

## Feedback loop

The Export stage has a **Results and feedback** panel. You can rate the post,
type its numbers, or upload an analytics screenshot: a free vision model
(Gemini, `GEMINI_API_KEY`; override with `GEMINI_VISION_MODEL`) reads the
metrics with a confidence each, and you correct or drop each reading before
anything is stored as a result. Low-confidence readings are flagged.

Everything lands in `feedback_events` (`content_machine/feedback/`). Learning
reads confirmed events only:

- The planner receives your best and worst past posts by engagement rate
  (computed from impressions and reactions, comments, reposts and shares when
  the platform does not report a rate) as `past_performance` context. With a
  few posts a year this is directional, so it is context, never a rule.
- `GET /api/workflow/feedback/summary` reports per-post results, the agent's
  angle for each post and the **edit similarity** between the agent's final
  draft and the version you approved (1.0 means approved unchanged).

When a post was scheduled through Buffer, **Pull results from Buffer** fetches
Buffer's post metrics (impressions, reach, reactions, comments, reposts, shares,
clicks, engagement rate) for each scheduled post and stores them as confirmed
results, once per Buffer refresh. This needs a personal Buffer API key with the
`insightsRead` scope; Buffer refreshes metrics about daily and stops 30 days
after sending.

API (under `/api/workflow/feedback`): `GET /items/{id}`, `POST /items/{id}/rating`,
`POST /items/{id}/buffer-sync`,
`POST /items/{id}/metrics`, `POST /items/{id}/screenshot` (multipart `file`),
`POST /batches/{batch_id}/confirm`, `GET /summary`.

## Evals

`python -m content_machine eval` replays the golden cases in `evals/cases`
through the real agent with recorded model outputs and runs deterministic
checks (format limits, banned phrases, author invariants, grounding, invented
facts absent, asks the author when needed, budgets, routing). CI runs it on
every PR and uploads the report. `--live` runs the same checks against real
providers; `--calibrate` measures how well each Council judge agrees with your
own accept/reject labels. Details: [evals/README.md](../evals/README.md).

## MCP server

`python -m content_machine mcp` serves these tools over stdio for Claude Desktop,
Claude Code or any MCP client: `list_content`, `create_content`, `run_agent`,
`continue_run`, `get_run`, `add_results`, `results_summary`. It calls the local
API from `serve` (loopback only), so it has the same access as the web UI.
`run_agent` and `continue_run` advance the run until it finishes or pauses, and
return the brief or the author questions for the client to put to you. There is
no tool to approve, export or schedule: those stay with you in the app. Setup:
see the README section "Use it from Claude Desktop (MCP)". Code:
`content_machine/mcp_server.py`; tests: `tests/test_mcp_server.py`.

## Limits today

- Local mode only. Hosted deployments return `503 agent_unavailable_hosted`
  and the UI hides the agent panel until a Postgres checkpointer is wired; checkpoints live in
  `CONTENT_MACHINE_HOME/agent_checkpoints.sqlite`.
- The plan step is not an operation, so a retried plan calls the model again.
- Research reads only the item's own material (source excerpts, notes,
  experience, interpretation); it does not fetch web pages yet.
- The grounding critic can miss a claim; it cannot certify one the evidence
  does not contain.
