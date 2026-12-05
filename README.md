# Content Machine

Local-first editorial pipeline that turns an engineer's own signals (feeds, repos, voice notes, past posts) into technical posts, with a panel of LLM judges scoring each draft against a fixed rubric and a human deciding what ships.

**The problem.** Prompting a model for "a LinkedIn post" yields fluent, generic text with no stake behind it. Content Machine does not generate from nothing.

**The invariant.** AI is used for extraction, synthesis, and editorial review, anchored in real human experience (transcripts, connector items, the author's approved drafts). It is never an unconstrained text generator. Output that cannot be traced to an input is a bug.

**What it does not do.** It never posts on its own. The optional [Buffer integration](#scheduling-with-buffer-optional) sends only an approved version, unchanged, when you press Schedule. The UI will not generate channel derivatives until you approve the exact text. Judge scores are a workflow aid for deciding where a draft needs work, not a guarantee of quality; the human reads and decides.

[![CI](https://github.com/prasadrane/Content-Machine/actions/workflows/ci.yml/badge.svg)](https://github.com/prasadrane/Content-Machine/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-blue)
![Node 22](https://img.shields.io/badge/Node-22-green)
![License MIT](https://img.shields.io/badge/License-MIT-blue)
![tests](https://img.shields.io/badge/tests-396%20backend%20%C2%B7%2086%20UI%20passing-green)
[![Live demo](https://img.shields.io/badge/live%20demo-vercel-black?logo=vercel)](https://content-machine-chi-lac.vercel.app)

## Live Demo

Live demo: **https://content-machine-chi-lac.vercel.app**

The public demo runs on free-tier Gemini quota with a synthetic persona and seeded data, so usage is limited and it may degrade or stop mid-flight. When quota runs out, results are replayed from seeded samples and labelled as replayed; a guided stepper in the demo banner walks the workflow (signal, council, approve, distribute, lessons). Locally, models and keys are whatever you configure (see Quickstart).

## Screenshots

Oracle feed archive with scored candidates:

![Oracle feed archive with scored candidates](docs/screenshots/01-oracle-archive.jpg)

Writer's Council peak-iteration banner:

![Council peak-iteration banner](docs/screenshots/02-council.jpg)

Distribute history drawer:

![Distribute history drawer](docs/screenshots/03-distribute.jpg)

Governed lessons store:

![Governed lessons store](docs/screenshots/04-lessons.jpg)

Screenshots show the seeded demo dataset (`content_machine/demo_seed.py`: public article metadata + synthetic scores, placeholder persona), not production data.

## Architecture

Flow: signals are scored, a draft goes to the 4-judge council, the human reviews the verdicts and either revises or moves the draft on, then channel derivatives are produced and approved edits feed a governed rules store.

```mermaid
flowchart LR
    FEEDS["Feeds: RSS · GitHub · LinkedIn"] --> ORACLE["Oracle scorer (median of 3 samples)"]
    ORACLE --> COUNCIL["Writer's Council (4 judges, rubric_v1, gate 9.0 ±0.3)"]
    COUNCIL --> APPROVE{"Human review & decision"}
    APPROVE --> |revise| COUNCIL
    APPROVE --> |accept| HUMANIZE["Humanize (anti-AI sanitizer + burstiness)"]
    HUMANIZE --> DIST["Distribution: LinkedIn · X · video · newsletter"]
    DIST --> LESSONS["Lessons store (governed editorial rules)"]
    LESSONS --> COUNCIL
    DB[("SQLite state")] -.-> ORACLE
    DB -.-> COUNCIL
    DB -.-> HUMANIZE
    DB -.-> DIST
```

## Subsystems Map

```
Content-Machine/
├── content_machine/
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
├── ui/                  # Modular React + Vite + Tailwind CSS Editorial Cockpit
└── tests/               # 100% Offline-Capable Test Suite (396 backend, 86 UI)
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
- **Editorial agent runs** (local mode): one durable LangGraph run per workflow item plans a brief, pauses for your approval, drafts, gets a Council review and revises under a code-owned routing policy, one step per request. It stops at "ready for your approval" and never approves or publishes. See [docs/agent.md](docs/agent.md).

## Engineering Highlights

- **N-Sample Median Consensus Scoring** ([content_machine/oracle/scorer.py](content_machine/oracle/scorer.py)). Single LLM-call scores are noisy, so a score is never trusted alone. `IdeaScorer` runs the scanner model concurrently N times (default 3, wired from `thresholds.idea_samples`) and takes `statistics.median` of the composite and of each dimension. The median drives a three-band verdict: pass at/above the gate, review inside the margin band, reject below it.
- **Frozen Rubric, Gated Council Loop** ([content_machine/council/](content_machine/council/)). The 4 judges score against [`council/rubric_v1.md`](council/rubric_v1.md), loaded read-only each deliberation — revising the rubric means a versioned commit, never a runtime mutation. [gate.py](content_machine/council/gate.py) holds the decision: raw composite ≥ 9.0, with a ±0.3 margin band triggering a resample, capped at 3 iterations. Per-judge z-normalization against `judge_score_history` ([normalize.py](content_machine/council/normalize.py)) only engages once every dimension has ≥ 30 samples; the gate default deliberately stays on the raw rule until calibration.
- **Two-Layer Model-Router Failover** ([content_machine/router/base.py](content_machine/router/base.py)). The adapters split failures into `ProviderError` (connection, timeout, retryable HTTP status) and `ModelError` (refusal, schema-invalid output after retries). The router consumes the distinction: a provider error advances to the next route for the same model; a model error abandons that model for the next one in the layer. A rolling `EndpointHealth` window also skips routes whose recent p50 latency exceeds `preferred_max_latency_s`.
- **Two-Tier Humanize with Deterministic Fallback** ([content_machine/humanize/](content_machine/humanize/)). The LLM rewrite tier can fail without failing the pipeline: [transformer.py](content_machine/humanize/transformer.py) catches router errors and runs the pure sanitizer on the original. The sanitizer ([sanitizer.py](content_machine/humanize/sanitizer.py)) purges 41 banned word variants and 26 puffery phrases, and its boundary-checked em-dash regex normalizes prose dashes to commas while leaving CLI flags (`--flag`) and Markdown dividers (`---`) intact. Sentence-length standard deviation is computed and reported per result as `burstiness_score`.
- **Doc-Drift Guard in CI** ([tests/test_doc_drift.py](tests/test_doc_drift.py)). Offline pytest checks bind README judge-model lines to `config.json`, the AGENTS.md rule cap to `lessons/store.py`, the 120–280 word-count rule to `editorial/rules.py`, and every council model to the AGENTS.md routable allowlist. A doc edit that diverges from config truth fails the build.
- **Public-Demo Isolation** ([content_machine/config.py](content_machine/config.py), [content_machine/demo_seed.py](content_machine/demo_seed.py), [content_machine/api/rate_limit.py](content_machine/api/rate_limit.py)). `DEMO_MODE=1` re-points all LLM roles at free-tier Gemini flash models, skips syncing the real author profile into the store, and seeds a synthetic "John Doe" showcase persona instead. In-memory middleware caps public `POST /api/*` traffic at 10 requests per IP per minute.

## Technology Stack

| Technology | Responsibility |
| --- | --- |
| Python 3.11+ · FastAPI · Uvicorn | Backend engine, REST API, static SPA serving |
| Pydantic v2 | Config models and structured-output schemas |
| `httpx` · `anthropic` SDK · `requests` | Free providers (Groq, OpenRouter, Gemini, Cloudflare), optional relay, feed fetches |
| SQLite (stdlib `sqlite3`) | All persistent state — no external database service |
| faster-whisper (optional install) | CPU int8 transcription, run as a CLI subprocess |
| React 18 · Vite 6 · Tailwind CSS 3 | Editorial cockpit UI |
| Vitest · Testing Library · jsdom | UI test stack |
| GitHub Actions | CI: backend pytest job + UI vitest job |
| Vercel | Public demo hosting (SPA build + Python API function) |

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
.venv/bin/python -m content_machine doctor   # every line should say [ok]
.venv/bin/python -m content_machine serve    # Windows: .venv\Scripts\python -m content_machine serve
```

Open **http://127.0.0.1:8080**.

### How model routing works

With any free key set, every model role (writer, scanner, council judges) uses the free providers first and falls through to the next one on a rate limit or unusable output. Order: Cloudflare Workers AI, Gemini, Groq, OpenRouter; change it with `CONTENT_MACHINE_AI_PROVIDERS=groq,gemini`. If a provider renames a model, override it with `<PROVIDER>_MODEL_STRONG` / `_FAST` (see `.env.example`).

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

# Generate per-post image prompts (§28) for the Windmill Idea Bank
python -m content_machine imageprompts "path/to/Prasad Windmill Idea Bank.xlsx" --rows 2-26
# Preview without writing: add --dry-run
```

## Quality Gates

- **Offline test suite**: 100% offline-capable, zero live network access or API calls — 396 backend tests, 86 UI tests. Scope and run details: [docs/testing.md](docs/testing.md).
  ```bash
  python -m pytest tests -q   # backend (also: python -m unittest discover -s tests)
  cd ui && npx vitest run     # frontend
  ```
- **CI**: GitHub Actions on `ubuntu-latest` — backend pytest job and UI vitest job on every push/PR (`.github/workflows/ci.yml`).
- **Doc-drift guard**: `tests/test_doc_drift.py` pins documentation claims to code and config truth (README judge-model lines vs `config.json`, active-rule cap vs `lessons/store.py`, the 120–280 word-count rule vs `editorial/rules.py`, routable models vs the AGENTS allowlist). Any doc/code divergence fails CI.
- **Frozen rubric**: `council/rubric_v1.md` is versioned and immutable at runtime; publish gate is raw consensus ≥ 9.0 (margin ±0.3) over at most 3 iterations.
- **Score normalization**: per-judge raw scores are z-normalized against historical distributions, gated at `n ≥ 30` samples (`normalization_min_samples`), so sparse history never distorts the gate.

## Documentation

- [docs/agent.md](docs/agent.md) — editorial agent runs: LangGraph graph, statuses, API
- [ARCHITECTURE.md](ARCHITECTURE.md) — subsystem deep-dive, data flow, state model
- [docs/testing.md](docs/testing.md) — test scope, offline guarantees, how to run
- [docs/deployment.md](docs/deployment.md) — local and Vercel demo deployment
- [docs/adr/README.md](docs/adr/README.md) — candidate architecture decision records (awaiting owner confirmation)
- [SECURITY.md](SECURITY.md) — vulnerability reporting and implemented security mechanisms

## License

MIT — see [LICENSE](LICENSE).
