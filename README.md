# Content Machine

**Turn your real work into posts, without AI inventing your story.**

Paste your notes. An AI agent plans a post, checks each claim against what you wrote, and asks you when it finds no support. You approve the final text; nothing is published without you.

**[Try the live app](https://content-creator-machine.vercel.app)**: free, no login.

[![CI](https://github.com/prasadrane/Content-Machine/actions/workflows/ci.yml/badge.svg)](https://github.com/prasadrane/Content-Machine/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-blue)
![Node 22](https://img.shields.io/badge/Node-22-green)
![License MIT](https://img.shields.io/badge/License-MIT-blue)
[![Live app](https://img.shields.io/badge/live%20app-vercel-black?logo=vercel)](https://content-creator-machine.vercel.app)

| I want to... | Start here |
| --- | --- |
| **Write posts with it** | [Use it](#use-it), then [run it on your own computer](#quickstart) |
| **See how it works inside** | [How it's built](#how-its-built), then the [agent workflow](#agentic-workflow) |

## Use it

It is made for engineers who have real work to talk about and little time to write.

- **It checks claims against your notes.** When the agent finds no support for a planned claim, you can answer it or drop it.
- **You stay in control.** A suggested draft is only saved when you save it, and the agent saves its drafts as new versions. You can only export the exact version you approved.
- **It keeps your writing rules.** Suggested rules wait until you accept or dismiss them.
- **It is free to try.** The live app runs on free AI quotas shared by all visitors. If they run out for the day, you can still write, approve and export.
- **You can run it yourself.** Your workspace then stays on your computer. Text you use with AI still goes to the provider you choose.

**On the live app**, the path is always **Idea → Draft & review → Approve → Export**:

- Each browser gets its own private workspace. Clearing site data or switching device starts a new one.
- A new workspace comes with a sample author (John Doe), five public feeds, starter writing rules and two example posts. Replace the profile with your own.
- The agent runs three times a day for the whole site, in a [shorter form](docs/agent.md#on-the-hosted-site), and needs at least 40 words of notes. Single AI drafts and reviews are separate from that limit.
- Buffer scheduling and results tracking only work when you [run it yourself](#quickstart).

**Know the limits.** The claim check uses AI and can miss things, so read the draft before you approve it. Drafts also stay close to the wording of your notes, so expect to edit them.

## How it's built

A LangGraph agent with a FastAPI backend and a React UI, running on Vercel and Neon Postgres. The model proposes; code decides what counts as evidence, when to revise and when to stop.

| Problem | How it is handled |
| --- | --- |
| **AI states things that never happened** | A quote only counts as evidence if code finds it word for word in your material. |
| **A better-scoring draft can be less honest** | The agent keeps the draft with the fewest unsupported claims, and only then compares scores ([`_best_attempt`](content_machine/agent/graph.py)). |
| **People need to stay in charge** | Runs pause for you to approve the brief and answer open questions. The agent has no way to approve or publish. |
| **Free AI services fail or run out** | Calls fall through to another provider. A run that hits a limit waits, then continues from its last saved step. |
| **An open site can run up costs** | Every AI call is reserved against a shared daily limit before it is made. |
| **Changes can quietly break an agent** | Every pull request runs 9 recorded agent cases and more than 1,600 automated tests, including agent runs on real Postgres. |

**One example.** In a test run, the agent's second draft scored higher than its first but contained four claims with no evidence. The agent put the first draft back and said why.

**Built with AI.** I set the direction, made the product decisions and approved what went live. [Claude Code](https://claude.com/claude-code) wrote much of the code, and the commit history credits it.

Read on for the [agent workflow](#agentic-workflow), [architecture](#architecture) and [engineering highlights](#engineering-highlights).

## Screenshots

Taken from the live app on 27 December 2026, using its built-in sample content.

**Your content.** Every piece shows which of the four stages it is in.

![Content list with the four workflow stages and two example posts](docs/screenshots/01-workflow.jpg)

**Draft & review.** A suggestion appears beside your saved draft. Nothing changes until you save it.

![Saved draft and AI suggestion side by side](docs/screenshots/02-draft-suggestion.jpg)

**Export.** Only the exact version you approved can be copied or downloaded.

![Approved post ready to copy or download](docs/screenshots/03-export.jpg)

**Lessons.** Reusable writing rules, with the history of how each one improved, and suggestions to accept or dismiss.

![Writing rules with revision history and pending suggestions](docs/screenshots/04-lessons.jpg)

**Settings.** Your profile and the feeds used by "Find ideas".

![Discovery sources in Settings](docs/screenshots/05-sources.jpg)

## Agentic workflow

One durable agent run per post. Each node is a plain Python function; LangGraph supplies the state machine, parallel fan-out, human-in-the-loop pauses and checkpoints. The model proposes; code decides what counts as evidence, when to revise and when to stop. Full detail: [docs/agent.md](docs/agent.md).

```mermaid
flowchart TD
    subgraph Inputs
        N["Your notes, experience, source excerpts"]
        PERF["Past results: ratings, metrics, screenshots, Buffer"]
    end
    N --> P["plan: structured brief, claims tagged with expected support"]
    PERF --> P
    P --> G{"brief gate: you approve, edit or cancel"}
    G -->|"Send, one per claim"| R1["researcher"] & R2["researcher"] & R3["researcher ..."]
    R1 & R2 & R3 --> A{"author gate: questions for unsupported claims"}
    A --> D["draft with verified evidence only"]
    D --> REV["council review: 4 judges"]
    D --> GR["grounding critic: claim to evidence ids"]
    REV & GR --> RT{"route: code policy"}
    RT -->|revise| D
    RT -->|stop| F["ready for your approval"]
    F --> H(["You approve, export, schedule"])
    H --> PERF
```

| Agentic pattern | Where it lives | Why it is there |
| --- | --- | --- |
| Planner with structured output | `agent/brief.py` | A typed brief you can read and edit before any drafting spends quota. |
| Parallel sub-agents (`Send` fan-out) | `agent/graph.py`, `agent/research.py` | One researcher per claim, run concurrently with a cap of 3 for free-tier limits. |
| Tool use with verification | `agent/material.py` | A BM25 `search_material` tool; a quote only counts if code finds it verbatim in the cited passage. |
| Human in the loop (`interrupt` / `Command(resume=)`) | `agent/graph.py`, `agent/runner.py` | Pauses for brief approval and for claims only you can back up. |
| Critic and reflection loop | `agent/grounding.py`, `agent/policy.py` | A grounding critic runs beside the council; unsupported claims force a revision even if scores pass. |
| Durable execution | `agent/runner.py`, `agent/storage.py` | SQLite checkpoints, leases and idempotent step ids: a run advances a few steps per request and survives restarts. |
| Evals as a CI gate | `agent/evals.py`, `evals/cases/` | Recorded model outputs replayed through the real graph with 11 deterministic checks on every PR; judge calibration with Cohen's kappa. |
| Learning from outcomes | `feedback/` | Ratings, typed metrics, analytics screenshots read by a free vision model (confirmed by you), Buffer post metrics and how much you edit drafts feed the planner as context. |
| MCP server | `mcp_server.py` | Claude Desktop or any MCP client can create items, run the agent and answer its pauses. No approve or publish tools by design. |

Models are free-tier by default (Groq, Gemini, OpenRouter, Cloudflare) with automatic fallback across providers.

## Architecture

Around the agent, the original pipeline still runs: signals are scored, drafts go to the 4-judge council, the human decides, channel derivatives are produced and approved edits feed a governed rules store.

```mermaid
flowchart LR
    FEEDS["Feeds: RSS · GitHub · LinkedIn"] --> ORACLE["Oracle scorer (median of 3 samples)"]
    ORACLE --> AGENT["Editorial agent run (LangGraph)"]
    AGENT --> COUNCIL["Writer's Council (4 judges, rubric_v1, gate 9.0 ±0.3)"]
    COUNCIL --> AGENT
    AGENT --> APPROVE{"Human review & approval"}
    APPROVE --> |accept| HUMANIZE["Humanize (anti-AI sanitizer + burstiness)"]
    HUMANIZE --> DIST["Distribution: LinkedIn · X · video · newsletter"]
    DIST --> BUFFER["Buffer schedule (optional)"]
    BUFFER --> FEEDBACK["Results: metrics, screenshots, ratings"]
    FEEDBACK --> AGENT
    DIST --> LESSONS["Lessons store (governed editorial rules)"]
    LESSONS --> COUNCIL
    MCP["MCP clients"] -.-> AGENT
    DB[("SQLite state + agent checkpoints")] -.-> AGENT
```

## Subsystems Map

```
Content-Machine/
├── content_machine/
│   ├── agent/           # LangGraph editorial agent: planner, parallel researchers, critic, policy, evals
│   ├── feedback/        # Results loop: ratings, metrics, screenshot vision, Buffer metrics, planner memory
│   ├── mcp_server.py    # MCP server (stdio) over the local API
│   ├── oracle/          # Subsystem 1: Signal Ingestion & N-sample Scorer (RSS, GitHub, LinkedIn)
│   ├── asr/             # Subsystem 2: Voice Intake & CPU-int8 faster-whisper Transcription
│   ├── interview/       # Subsystem 3: Deep Technical Interview & Thesis Synthesis
│   ├── council/         # Subsystem 4: Writer's Council Multi-Model Deliberation Loop
│   ├── humanize/        # Subsystem 5: Two-tier Anti-AI Transformer & Burstiness Guardrails
│   ├── distribution/    # Subsystem 7: Multi-Channel Cross-Distribution (X threads, Video scripts)
│   ├── lessons/         # Subsystem 8: Governed Editorial Rule Store & Diff Extractor
│   ├── imaging/         # Per-post image-prompt generation (fills visual master-prompt §28 template)
│   ├── profile/         # Subsystem 9: Author Persona, Domains & Negative Constraints
│   ├── router/          # LLM Model Gateway & Anthropic Protocol Messages Adapter
│   ├── storage/         # SQLite State, Audit Log, Migrations & Local Paths
│   └── api/             # FastAPI REST Server & Static SPA Serving
├── evals/               # Agent eval cases (recorded outputs) and calibration labels
├── ui/                  # Modular React + Vite + Tailwind CSS Editorial Cockpit
└── tests/               # Offline test suite (no network, no API keys)
```

## Core Capabilities

- **The Oracle**: Multi-feed connector (RSS/Atom with ETag caching, GitHub PRs/issues, LinkedIn Voyager) with 3-sample median consensus scoring against technical relevance and novelty.
- **Author Voice Grounding**: Codified author persona (Prasad Rane) and hard invariants enforced across all generation:
  1. *Zero Company Attribution* (never cite previous employers).
  2. *No False Corporate Employment* (no "my company today" or "our team at work").
  3. *Job-Status Agnostic Senior Tone* (speaks with architectural authority).
  4. *Current Operational Reality* (hands-on AI systems builder).
  5. *Zero Generic Praise & Emojis* (straight into the technical crux).
- **Writer's Council**: 4-judge parallel review board scoring drafts against the frozen `council/rubric_v1.md` (judge scores inform the human's decision; they do not publish anything):
  - **Narrative Judge** (`qwen3.8-max`): Narrative arc, personal stake, hook velocity.
  - **Punch Judge** (`qwen3.8-flash`): Directness, punchiness, visual rhythm.
  - **Depth Judge** (`qwen3.8-max`): Substantive depth, empirical grounding, timelessness.
  - **Slop Allergist** (`qwen3.8-flash`): Lexical/syntactic purity, purging AI tells.
- **Humanize Transformer**: Two-tier guardrail system combining an LLM generative rewrite pass with a deterministic sanitizer:
  - Purges 41 canonical AI-tell variants (*delve, tapestry, pivotal, testament, cornerstone, robust, etc.*) and 26 multi-word puffery phrases.
  - Refined em-dash normalization that preserves CLI flags (`--flag`) and Markdown dividers (`---`).
  - Burstiness measurement: sentence-length standard deviation computed and reported per output as `burstiness_score`.
- **Cross-Channel Distribution**: Transforms approved anchor posts into platform-native X/Twitter threads, spoken short-form video scripts (with `[Visual Cue]` and `[Camera Zoom]` markers), and newsletter digests.
- **Governed Lessons Store**: Editorial rules extracted from draft-vs-published diffs stay `pending` until a human approves them; rules typed by the operator are activated directly. Conflicting rules are flagged by embedding similarity.
- **Editorial agent runs**: see [Agentic workflow](#agentic-workflow) and [docs/agent.md](docs/agent.md).

## Engineering Highlights

- **N-Sample Median Consensus Scoring** ([content_machine/oracle/scorer.py](content_machine/oracle/scorer.py)). Single LLM-call scores are noisy, so a score is never trusted alone. `IdeaScorer` runs the scanner model concurrently N times (default 3, wired from `thresholds.idea_samples`) and takes `statistics.median` of the composite and of each dimension. The median drives a three-band verdict: pass at/above the gate, review inside the margin band, reject below it.
- **Frozen Rubric, Gated Council Loop** ([content_machine/council/](content_machine/council/)). The 4 judges score against [`council/rubric_v1.md`](council/rubric_v1.md), loaded read-only each deliberation — revising the rubric means a versioned commit, never a runtime mutation. [gate.py](content_machine/council/gate.py) holds the decision: raw composite ≥ 9.0, with a ±0.3 margin band triggering a resample, capped at 3 iterations. Per-judge z-normalization against `judge_score_history` ([normalize.py](content_machine/council/normalize.py)) only engages once every dimension has ≥ 30 samples; the gate default deliberately stays on the raw rule until calibration.
- **Two-Layer Model-Router Failover** ([content_machine/router/base.py](content_machine/router/base.py)). The adapters split failures into `ProviderError` (connection, timeout, retryable HTTP status) and `ModelError` (refusal, schema-invalid output after retries). The router consumes the distinction: a provider error advances to the next route for the same model; a model error abandons that model for the next one in the layer. A rolling `EndpointHealth` window also skips routes whose recent p50 latency exceeds `preferred_max_latency_s`.
- **Two-Tier Humanize with Deterministic Fallback** ([content_machine/humanize/](content_machine/humanize/)). The LLM rewrite tier can fail without failing the pipeline: [transformer.py](content_machine/humanize/transformer.py) catches router errors and runs the pure sanitizer on the original. The sanitizer ([sanitizer.py](content_machine/humanize/sanitizer.py)) purges 41 banned word variants and 26 puffery phrases, and its boundary-checked em-dash regex normalizes prose dashes to commas while leaving CLI flags (`--flag`) and Markdown dividers (`---`) intact. Sentence-length standard deviation is computed and reported per result as `burstiness_score`.
- **Doc-Drift Guard in CI** ([tests/test_doc_drift.py](tests/test_doc_drift.py)). Offline pytest checks bind README judge-model lines to `config.json`, the AGENTS.md rule cap to `lessons/store.py`, the 120–280 word-count rule to `editorial/rules.py`, and every council model to the AGENTS.md routable allowlist. A doc edit that diverges from config truth fails the build.
- **Open Access Without Accounts** ([content_machine/workflow/open_auth.py](content_machine/workflow/open_auth.py), [content_machine/workflow/provider_execution.py](content_machine/workflow/provider_execution.py)). The server signs an anonymous session for each browser and scopes every query to its owner id, so one visitor cannot read another's work. AI spend is reserved against a shared daily pool before each call, and [rate_limit.py](content_machine/api/rate_limit.py) caps `POST /api/*` at 10 requests per IP per minute per server instance.

## Technology Stack

| Technology | Responsibility |
| --- | --- |
| Python 3.11+ · FastAPI · Uvicorn | Backend engine, REST API, static SPA serving |
| LangGraph · langgraph-checkpoint-sqlite | Agent state machine, parallel fan-out, interrupts, durable checkpoints |
| MCP Python SDK | MCP server for Claude Desktop and other MCP clients |
| Pydantic v2 | Config models and structured-output schemas |
| `httpx` · `anthropic` SDK · `requests` | Free providers (Groq, OpenRouter, Gemini, Cloudflare), optional relay, feed fetches |
| SQLite (stdlib `sqlite3`) | All persistent state when run locally — no external database service |
| Neon Postgres · psycopg 3 | Workspaces on the hosted app |
| faster-whisper (optional install) | CPU int8 transcription, run as a CLI subprocess |
| React 19 · Vite 8 · Tailwind CSS 3 | Editorial cockpit UI |
| Vitest · Testing Library · jsdom | UI test stack |
| GitHub Actions | CI: backend pytest (3.11, 3.13) + agent eval suite + UI vitest and production build |
| Vercel | Hosts the live app (SPA build + Python API function) |

## Quickstart

You need Python 3.11+ and one free AI key. Node.js 22+ is only needed to rebuild the UI (a built copy is committed). No GPU required.

### 1. Get a free AI key (2 minutes)

Any one of these works; more than one gives automatic fallback when a free quota runs out:

| Provider | Get a key | Notes |
| --- | --- | --- |
| Groq | [console.groq.com/keys](https://console.groq.com/keys) | Fast; `GROQ_API_KEY` |
| Google Gemini | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | `GEMINI_API_KEY` |
| OpenRouter | [openrouter.ai/keys](https://openrouter.ai/keys) | Free models, 50 requests/day; `OPENROUTER_API_KEY` |
| Cloudflare Workers AI | [setup guide](docs/implementation/cloudflare-workers-ai-setup.md) | `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN` |

### 2. Install with one command

```bash
git clone https://github.com/prasadrane/Content-Machine.git
cd Content-Machine
./scripts/setup.sh                 # macOS / Linux / WSL
# Windows PowerShell:
# powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

The script creates `.venv`, installs dependencies, copies `.env.example` to `.env`, builds the UI if npm is available, and runs a setup check.

### 3. Add your key and start

Put your key in `.env` (for example `GROQ_API_KEY=gsk_...`), then:

```bash
.venv/bin/python -m content_machine doctor               # every line should say [ok]
.venv/bin/python -m content_machine doctor --check-keys  # one tiny call per provider: is each key accepted?
.venv/bin/python -m content_machine serve                # Windows: .venv\Scripts\python -m content_machine serve
```

Open **http://127.0.0.1:8080**.

### 4. Run the agent on your first post

1. Open the **Workflow** tab and create a new item (a title and where it will be posted).
2. In the idea stage, paste your notes: what you saw, built or measured. The agent only claims what this material supports.
3. In the draft stage, press **Run the agent**. It plans a brief and pauses: **Approve brief**, or **Edit brief** first.
4. If a claim has no support in your notes, it asks you. Answer, or press **Drop these claims**.
5. When the run says it is ready, the draft is saved as a new version. Review it, then approve, export or schedule it.

The timeline under the button shows each step as it finishes. Leaving is safe: open the item again and its latest run is back where it stopped.

### If something goes wrong

Run errors name the fix. The common ones:

| Code | What it means | Fix |
| --- | --- | --- |
| `ai_not_configured` | No AI provider is set up | Add a free key to `.env` and restart `serve` |
| `ai_key_rejected` | A provider refused the key (HTTP 401/403); the message names the variable | Copy the key again, then `doctor --check-keys` |
| `ai_rate_limited` | Every provider hit its free quota | Nothing; the run parks as `waiting_for_quota` and retries on its own while the page is open. A second provider's key gives fallback |
| `ai_unreachable` | No provider answered (network, proxy or timeout) | Check your connection, then **Retry from where it stopped** |
| `ai_all_failed` | Providers answered but none gave usable output | Retry; if it repeats, set `<PROVIDER>_MODEL_STRONG` to another model |
| `agent_unavailable_hosted` | This hosted site has not switched agent runs on | Follow [docs/deployment.md](docs/deployment.md), or run `serve` on your own machine |

Your saved draft is never touched by a failed run.

### How model routing works

With any free key set, every model role (writer, scanner, council judges) uses the free providers first and falls through to the next one on a rate limit or unusable output. Order: Cloudflare Workers AI, Gemini, Groq, OpenRouter; change it with `CONTENT_MACHINE_AI_PROVIDERS=groq,gemini`. The live app uses Gemini first, then Cloudflare. If a provider renames a model, override it with `<PROVIDER>_MODEL_STRONG` / `_FAST` (see `.env.example`).

A paid Anthropic Messages-protocol relay is optional. If `ANTHROPIC_BASE_URL` and `ANTHROPIC_AUTH_TOKEN` are set it becomes the last-resort fallback, using the models in `config.json`. `CONTENT_MACHINE_AI=relay` uses only the relay.

### Manual install

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then add a key
npm --prefix ui ci && npm --prefix ui run build   # optional: rebuild the UI
python -m content_machine serve
```

### Development mode

Run backend and frontend with hot reload:

```bash
# Terminal 1: backend
python -m content_machine serve --reload

# Terminal 2: UI dev server
cd ui
npm run dev
```

Vite proxies `/api` to the backend (`BACKEND_PORT`, default `8080`); the dev server listens on `PORT` (default `5174`).

### Scheduling with Buffer (optional)

If you use [Buffer](https://buffer.com) (its free plan includes one API key), you can schedule an approved post straight from the Workflow tab:

1. In Buffer, open Settings > API and create an API key.
2. Add it to `.env` as `BUFFER_API_KEY=...` and restart `serve`.
3. On an approved item's export screen, open **Schedule with Buffer**, pick channels, and choose the next queue slot or a specific time.

The server loads the approved, digest-checked text itself, so nothing else can be sent. Threads (multi-post exports) aren't supported yet. Buffer scheduling is available only when running locally, never on a hosted deployment.

### Use it from Claude Desktop (MCP)

Start `python -m content_machine serve`, then add this to Claude Desktop's `claude_desktop_config.json` (use the Python from your Content Machine environment):

```json
{"mcpServers": {"content-machine": {"command": "python",
  "args": ["-m", "content_machine", "mcp", "--api", "http://127.0.0.1:8080"]}}}
```

Tools: `list_content`, `create_content`, `run_agent`, `continue_run`, `get_run`, `add_results`, `results_summary`. The agent pauses come back to the client as questions for you; approving and scheduling stay in the app.

## CLI Usage

```bash
# Score ideas from developer RSS feeds
python -m content_machine oracle --rss https://dev.to/feed

# Run Writer's Council evaluation on a draft post
python -m content_machine council draft.md

# De-AI and humanize any draft text
python -m content_machine humanize draft.txt --channel linkedin_post --tone pragmatic_architect

# Extract editorial rules from draft vs published diff
python -m content_machine lessons diff draft_v1.md published.md

# Synthesize cross-channel derivative assets
python -m content_machine distribute post.md --slug my-post

# Run the agent eval suite offline (what CI runs); --live uses real providers
python -m content_machine eval

# Serve the MCP tools over stdio (needs `serve` running)
python -m content_machine mcp

# Generate per-post image prompts (§28) for the Windmill Idea Bank
python -m content_machine imageprompts "path/to/Prasad Windmill Idea Bank.xlsx" --rows 2-26
# Preview without writing: add --dry-run
```

## Quality Gates

- **Offline test suite**: no live network access or API calls; run counts are in CI. Scope and run details: [docs/testing.md](docs/testing.md).
  ```bash
  python -m pytest tests -q   # backend
  cd ui && npx vitest run     # frontend
  ```
- **CI**: GitHub Actions on `ubuntu-latest` — backend pytest on Python 3.11 and 3.13, a lint step, the agent eval suite (`python -m content_machine eval`, report uploaded as an artifact), UI vitest and the production UI build (`npm run build`, what Vercel runs) on every push/PR and weekly (`.github/workflows/ci.yml`). Dependabot opens dependency update PRs.
- **Doc-drift guard**: `tests/test_doc_drift.py` pins documentation claims to code and config truth (README judge-model lines vs `config.json`, active-rule cap vs `lessons/store.py`, the 120–280 word-count rule vs `editorial/rules.py`, routable models vs the AGENTS allowlist). Any doc/code divergence fails CI.
- **Frozen rubric**: `council/rubric_v1.md` is versioned and immutable at runtime; publish gate is raw consensus ≥ 9.0 (margin ±0.3) over at most 3 iterations.
- **Score normalization**: per-judge raw scores are z-normalized against historical distributions, gated at `n ≥ 30` samples (`normalization_min_samples`), so sparse history never distorts the gate.

## Documentation

- [docs/agent.md](docs/agent.md) — editorial agent: LangGraph graph, statuses, API, feedback loop, evals, MCP
- [ARCHITECTURE.md](ARCHITECTURE.md) — subsystem deep-dive, data flow, state model
- [docs/testing.md](docs/testing.md) — test scope, offline guarantees, how to run
- [docs/deployment.md](docs/deployment.md) — local and Vercel deployment
- [docs/adr/README.md](docs/adr/README.md) — candidate architecture decision records (awaiting owner confirmation)
- [SECURITY.md](SECURITY.md) — vulnerability reporting and implemented security mechanisms

## License

MIT — see [LICENSE](LICENSE).
