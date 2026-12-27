# AGENTS.md — Content Machine Guide for Autonomous Agents

This document is the primary operational guide for AI agents working in this repository. Follow the conventions, protocols, and architectural invariants documented below.

---

## 1. System Overview & Core Philosophy

**Content Machine** is a local-first, multi-model AI editorial engine designed to transform real engineering signals and lived experiences into high-signal content (LinkedIn posts, X/Twitter threads, short-form video scripts, newsletter digests).

### Core Invariant
> **AI as extraction, synthesis, and editorial engine anchored in lived human experience; NEVER an unconstrained text generator.**
> Never hallucinate metrics, personal anecdotes, or technical facts. All output must be strictly grounded in raw transcripts, connector items, or approved drafts.

---

## 2. Architecture & Subsystems Map

The codebase is organized under `content_machine/` with companion UI, tests, and frozen knowledge:

```
Content-Machine/
├── AGENTS.md                     # Agent guide & operational instructions (this file)
├── ARCHITECTURE.md               # Subsystem deep-dive, data flow, state model
├── config.json                   # Router routes, model mappings, thresholds, RSS feeds
├── requirements.txt              # Backend deps (requirements-dev.txt adds pytest)
├── content_machine/              # Core Python package
│   ├── __main__.py               # CLI entrypoint (serve, doctor, eval, mcp, oracle, council, transcribe, lessons, distribute, ...)
│   ├── bootstrap.py              # Shared wiring: config, router, connectors for CLI and API
│   ├── diagnostics.py            # `doctor` checks and `doctor --check-keys` live key probe
│   ├── mcp_server.py             # MCP stdio server (create items, run the agent, answer pauses; no approve/publish)
│   ├── config.py                 # Configuration loader (Pydantic-based)
│   ├── schemas.py                # Pydantic schemas (scores, council, rules, items)
│   ├── agent/                    # Editorial agent: LangGraph graph of plain-function steps
│   │   ├── graph.py              # Plan -> brief gate -> parallel researchers -> author gate -> draft -> review + grounding -> route
│   │   ├── runner.py             # Step-at-a-time advance, leases, quota parking, user-safe errors
│   │   ├── brief.py · research.py · material.py · grounding.py · policy.py
│   │   ├── evals.py · calibration.py   # Replayed-output eval suite (CI gate) and judge calibration
│   │   └── routes.py · storage.py      # /api/workflow/agent endpoints and run/event tables
│   ├── api/
│   │   └── app.py                # FastAPI app (REST API + static file SPA fallback)
│   ├── asr/                      # Subsystem 2: Audio Speech Recognition
│   │   ├── batch.py              # faster-whisper int8 batch transcription
│   │   ├── live.py               # whisper.cpp streaming monitor callback
│   │   └── transcript.py         # Transcript formatting & validation
│   ├── connectors/               # Subsystem 1: Input Ingestion
│   │   ├── base.py               # BaseConnector, ConnectorItem, ConnectorResult
│   │   ├── rss.py                # RSS/Atom connector with ETag/If-None-Match caching
│   │   ├── github.py             # GitHub closed issues/PRs connector
│   │   └── linkedin.py           # LinkedIn Voyager API session connector
│   ├── council/                  # Subsystem 4: Writer's Council
│   │   ├── loop.py               # Council iteration loop, quorum, revision, break-with-best
│   │   ├── obfuscate.py          # Authorship & model-fingerprint stripping
│   │   └── normalize.py          # Per-judge historical z-score normalization
│   ├── feedback/                 # Ratings, metrics, analytics screenshots (vision), Buffer results
│   ├── distribution/             # Subsystem 6: Derivative Channel Formats
│   │   └── engine.py             # X threads, short-form video scripts, newsletters
│   ├── lessons/                  # Subsystem 5: Governed Lessons Store
│   │   ├── differ.py             # Diff analysis between draft and published post
│   │   └── store.py              # Human approval gate, cosine embedding conflict checks
│   ├── oracle/                   # Subsystem 1: Idea Scoring & Ranking
│   │   ├── scorer.py             # N-sample aggregated idea scoring
│   │   └── oracle.py             # Oracle orchestrator (connectors -> dedup -> score)
│   ├── publishing/
│   │   └── buffer.py             # Optional Buffer scheduling (BUFFER_API_KEY, local only)
│   ├── router/                   # LLM Routing Foundation
│   │   ├── base.py               # ModelRouter with 2-layer failover (provider + model)
│   │   ├── free_providers.py     # Free-tier REGISTRY: Cloudflare, Gemini, Groq, OpenRouter
│   │   ├── openai_compatible.py  # Groq / OpenRouter adapter (bounded 429 Retry-After wait)
│   │   ├── gemini.py · cloudflare_workers_ai.py
│   │   ├── diagnose.py           # Turns routing failures into ai_key_rejected / ai_rate_limited / ... messages
│   │   └── messages_adapter.py   # Anthropic Messages protocol relay (optional last fallback)
│   ├── storage/                  # Local State & SQLite
│   │   ├── paths.py              # Filesystem paths under CONTENT_MACHINE_HOME
│   │   └── db.py                 # SQLite connection, migrations, FK/schema enforcement
│   └── workflow/                 # Creator workflow: durable items, versions, approvals, exports, guests, hosted auth
├── council/
│   └── rubric_v1.md              # Frozen versioned rubric for Writer's Council
├── knowledge/                    # Voice & style seeds copied to user storage
│   ├── 01_style-guide.md
│   ├── 02_voice-guide.md
│   └── 03_content-lessons.md
├── tests/                        # Backend pytest suite (1,000+ tests, fully offline)
└── ui/                           # Minimalist React + Vite + Tailwind CSS SPA
    ├── src/
    │   ├── App.jsx               # Declarative root shell (≤70 lines)
    │   ├── main.jsx              # Vite entrypoint
    │   ├── app/                  # App-level registry & orchestration (tabs, useServerHealth, useSharedFlow)
    │   ├── api/                  # Dedicated API clients (oracle, council, distribute, profile, etc.)
    │   ├── hooks/                # Reusable UI hooks (useVoiceRecording, useCopyToClipboard)
    │   ├── lib/                  # Shared domain constants & topic helpers (topics, constants)
    │   └── components/           # Feature slices & presentational components
    │       ├── ui/               # Presentational primitives (TabBtn)
    │       ├── oracle/           # Subsystem 1: Cockpit, CandidateStream, HUD, Archive, Interview
    │       ├── council/          # Subsystem 4: DraftingStudio, VerdictPanel, HistoryTimeline, HumanizedDraftCard
    │       ├── distribute/       # Subsystem 6: AnchorForm, OutputPreviews, PlatformConfigModal
    │       ├── lessons/          # Subsystem 5: RulesLists, ProposalsQueue, DiffExtractor, CustomRuleCard
    │       ├── audio/            # Subsystem 2: Voice intake, transcript recorder
    │       └── profile/          # Author persona, core themes, voice invariants
    ├── package.json
    └── vite.config.js
```

---

## 3. Critical Environment Realities & Gotchas

Be aware of the local deployment realities before running code or suggesting modifications:

### 1. Model Gateway & Auth
- **Default: free providers.** With any of `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY` or `CLOUDFLARE_ACCOUNT_ID`+`CLOUDFLARE_API_TOKEN` set, `load_config()` switches every model role to the `free-strong` / `free-fast` aliases and `bootstrap.make_router()` tries the free providers in `router/free_providers.py` `REGISTRY` order, falling through on rate limits and bad output. Groq and OpenRouter use `router/openai_compatible.py`. `CONTENT_MACHINE_AI=auto|free|relay` controls this; `python -m content_machine doctor` shows which path is active.
- **Hosted guests** are metered and may only dispatch to providers with `guest_allowed=True` (Cloudflare, Gemini); others are skipped before any budget reservation.
- **Optional paid relay** (kept as the last-resort fallback in free mode, or the only route with `CONTENT_MACHINE_AI=relay`):
- **Route**: Model requests route through a custom relay (`token_plan_relay`) implementing the Anthropic Messages protocol at `/apps/anthropic`.
- **Authentication Header**: Uses Bearer token via `ANTHROPIC_AUTH_TOKEN` (read from env or config). `ANTHROPIC_API_KEY` in env is often a placeholder and will fail with 401 if passed as `x-api-key`.
- **Allowed Models**: Only specific models are active on the relay:
  - Writer: `qwen3.8-max`
  - Council Judges: `qwen3.8-max` (Narrative Judge, Depth Judge), `qwen3.8-flash` (Punch Judge, Slop Allergist)
  - Scanner: `qwen3.8-flash`
  - *Do NOT route to*: `qwen3.6-plus` (403), `qwen3.6-max`, `qwen3.7-plus`, `qwen3.6-flash`, or `qwen3.8-opensource`.
- **Structured Outputs**:
  - `qwen3.6-flash` cannot use `messages.parse` / `response_format=json_object` (returns HTTP 400). `MessagesAdapter` automatically degrades to explicit JSON prompting and local Pydantic validation.
  - Pydantic validation is mandatory on all outputs client-side; models do not enforce numeric bounds (e.g. `le=10`) natively.

### 2. Hardware & Platform
- **OS**: Windows (PowerShell / cmd).
- **Console Encoding**: When printing to stdout, avoid unhandled raw Unicode/emojis that could cause `UnicodeEncodeError` on Windows consoles. Use safe ASCII fallbacks or encoding handlers.
- **Hardware**: CPU-only Intel Core i7 (Iris Xe, no CUDA GPU).
  - ASR must use `faster-whisper` with `compute_type="int8"` or `whisper.cpp`.
  - Do NOT introduce GPU-only libraries like NeMo Parakeet unless running in an external CUDA environment.

### 3. State & Storage Isolation
- Production data is stored in `~/.content_machine/` (`CONTENT_MACHINE_HOME`).
- **In tests**, always isolate storage by setting `os.environ["CONTENT_MACHINE_HOME"] = tempfile.mkdtemp(...)` before importing `content_machine.storage` modules.

---

## 4. Development Workflow & TDD Mandate

### Test-Driven Development (TDD)
- **Every new feature, bug fix, or refactor must follow TDD**:
  1. Write failing tests in `tests/test_<subsystem>.py`.
  2. Implement the minimal code in `content_machine/<subsystem>/`.
  3. Run the test suite and verify all tests pass.
  4. Refactor if necessary while maintaining green tests.

### Running Tests
All unit tests run offline without network access or live API calls:
```powershell
# Run the backend suite (what CI runs, ~30 s)
python -m pytest tests -q

# Run one subsystem
python -m pytest tests/test_router.py -q
python -m pytest tests/test_agent.py tests/test_live_path_smoke.py -q

# Agent eval suite (replayed model outputs, also a CI gate)
python -m content_machine eval

# Run frontend test suite (Vitest, 380+ tests offline) and the production build
cd ui
npm test          # or npx vitest run
npm run build     # CI also builds, as Vercel does
```

### UI Architectural Invariants
- **No raw fetch() outside `ui/src/api/`**: All network calls must go through typed domain clients.
- **Open-Closed Principle (OCP)**: New tabs are registered in `ui/src/app/tabs.js` without modifying `App.jsx`.
- **Target ≤300 lines/file**: Hard cap 350 lines (orchestrators only). App.jsx target ≤120 lines.
- **Consistent editorial theme**: Use the shared `cm-*` styles and tokens in `ui/src/index.css` for page headers, panels, fields, actions, and feedback. Follow `docs/ui-style-system.md`; avoid conflicting local visual overrides.

### Live Smoke Verification
To run the live council smoke test with actual LLM calls (requires active relay & credentials):
```powershell
$env:CONTENT_MACHINE_LIVE="1"
python tests/live_council_smoke.py
```

---

## 5. Running & Interacting with the Application

### 1. Web Application & API
```powershell
# Start FastAPI backend + bundled React UI (default port 8080)
python -m content_machine serve --port 8080

# Browser access
http://127.0.0.1:8080
```

### 2. Frontend Development (Vite Dev Server)
```powershell
cd ui
npm install
npm run dev
# Proxy is configured to forward /api requests to http://127.0.0.1:8080
```

### 3. Rebuilding Frontend
```powershell
cd ui
npm run build
# Compiles SPA to ui/dist, which is served statically by FastAPI
```

### 4. Setup check & publishing
```powershell
python -m content_machine doctor   # Python, .env, AI provider, Workflow tab, UI build
```
- `serve` fills `CONTENT_MACHINE_WORKFLOW_MODE=trusted_local` and `CONTENT_MACHINE_LOCAL_OWNER_ID` when unset on a non-hosted machine (`diagnostics.local_defaults`).
- Buffer scheduling (`publishing/buffer.py`, `workflow/buffer_routes.py`) is opt-in via `BUFFER_API_KEY`, trusted-local only, and sends only the server-loaded approved export. Never add a path that posts unapproved text or posts without an explicit user action.

### 5. CLI Subcommands
```powershell
# Ingest and score ideas from developer RSS feeds
python -m content_machine oracle --rss https://dev.to/feed --no-persist
python -m content_machine oracle --all --fetch-only

# Ingest GitHub closed issues/PRs
python -m content_machine oracle --github owner/repo

# Ingest LinkedIn feed/profile updates (requires session cookie)
python -m content_machine oracle --linkedin feed --li-at "<cookie>"

# Run Writer's Council on a draft
python -m content_machine council path/to/draft.md

# Transcribe audio file (CPU-int8)
python -m content_machine transcribe recording.wav --model small --save transcript.md

# Governed lessons store management
python -m content_machine lessons diff draft_v1.md published_final.md
python -m content_machine lessons list
python -m content_machine lessons approve <rule_id>
python -m content_machine lessons reject <rule_id>

# Cross-channel distribution engine
python -m content_machine distribute path/to/post.md --slug my-post

# Strip AI tells from a draft
python -m content_machine humanize draft.md --channel linkedin_post --tone punchy_direct

# Idea bank (Excel): list | add | pack
python -m content_machine idea-bank list

# Image prompt generation
python -m content_machine imageprompts IdeaBank.xlsx --dry-run
```
Subcommands: `serve`, `doctor`, `eval`, `mcp`, `oracle`, `council`, `transcribe`, `lessons` (list/approve/reject/diff), `distribute`, `humanize`, `idea-bank` (list/add/pack), `imageprompts`.

---

## 6. Subsystem Architectural Invariants

1. **The Oracle**:
   - Never rely on a single score pass. Always use N-sample median aggregation (`idea_samples: 3`).
   - RSS connector must use ETag / If-None-Match headers to prevent duplicate pulls.
2. **Writer's Council**:
   - Authorship must be obfuscated before passing drafts to judges (strips model tags, author hints).
   - Rubric format (`council/rubric_v1.md`) is frozen; do not modify rubric markdown dynamically during execution.
   - Raw scores are z-normalized against historical per-judge distribution once `min_samples >= 30`.
   - Never show a judge its prior scores on the same draft.
3. **Governed Lessons Store**:
   - `03_content-lessons.md` must **never** be auto-appended directly without a human approval gate.
   - Proposed rules must be checked for semantic duplication/conflict using cosine similarity over embeddings.
   - Hard cap of active rules (default: 150, `lessons/store.py` `DEFAULT_CAP`) is strictly enforced to prevent context bloat and rule drift.
4. **Distribution Engine**:
   - All derivative assets (X threads, video scripts, newsletters) must be strictly grounded in the approved anchor post.
   - Scripts must include production visual markers (`[Visual Cue]`, `[Camera Zoom]`, `[Pause]`).
5. **Slop Suppression**:
   - Negative constraints live in `02_voice-guide.md`.
   - Surface regex lints are weak pre-filters; primary quality control is the human approval gate.

---

## 7. Protocol for Autonomous Agents

Before beginning work:
1. **Codebase Orientation**: Query `codebase-memory` MCP (`list_projects`, `get_architecture`) to inspect the current graph.
2. **Consult History**: Check `ARCHITECTURE.md`, `docs/`, and `spikes/RESULTS.md` for design context and verified findings (a local, git-ignored `NOTES.md` may also exist).
3. **Strict TDD**: Write or update tests in `tests/` before modifying implementation code.
4. **Preserve Documentation**: Keep comments, docstrings, and plan alignments intact.
5. **Regression Verification**: Run `python -m pytest tests -q` (and `npm test` in `ui/` for UI changes) and verify 0 failures before reporting task completion.
