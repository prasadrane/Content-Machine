# Testing

How the test suite is laid out, why it never touches the network, how to run it, and what CI runs. Counts were measured on 2026-12-07 (Linux, Python 3.13, Node 22).

## Strategy: offline-first

The whole suite runs with no live network calls and no real model usage. This is structural, not a convention:

- Outbound HTTP goes through a few seams: `requests` in the connectors, `httpx` in the free-provider adapters, and the model router for every LLM call. Tests patch those seams at their import location (for example `patch("content_machine.connectors.rss.requests.get")`, or an `httpx.MockTransport` for the OpenAI-compatible adapter).
- API tests use FastAPI's `TestClient` (in-process ASGI, no socket).
- A developer's real `.env` never reaches a test. `content_machine/config.py` loads `.env` when it is first imported, searching upward from the package folder, so a worktree under the repo still finds the main checkout's `.env`. `tests/conftest.py` sets `CONTENT_MACHINE_SKIP_DOTENV=1` before any test imports it, which turns that load off (`config.load_local_env`). Its autouse fixture then removes every AI key, routing and relay variable already in the shell (`GROQ_API_KEY`, `GEMINI_API_KEY`, `CONTENT_MACHINE_AI`, `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, ...) before each test. Without both steps, a relay base URL in the shell plus a token from `.env` made the paid relay a live fallback route, and a test that fakes a Groq 429 then called the real relay. `test_ai_mode.py` guards both steps. `tests/conftest.py` also fakes the one DNS lookup made by the RSS feed-URL guard (`connectors.rss._resolve_host`), so `validate_feed_url` never hits real DNS: IP literals resolve to themselves, `localhost` to 127.0.0.1, any other name to a public test address. Other clients keep real DNS. Set `CONTENT_MACHINE_REAL_DNS=1` to turn the fake off.
- Storage tests point `CONTENT_MACHINE_HOME` at a temporary folder, so nothing touches `~/.content_machine`.
- Live checks are opt-in and excluded by name: `tests/live_*.py` (council, discovery, Postgres) don't match the `test_*.py` pattern, and connector live smoke runs need `CONTENT_MACHINE_LIVE=1`. None of them run in CI.

## Layers

### Backend (`tests/`, pytest, 111 files, ~1,060 tests)

Grouped by subsystem: oracle, council, humanize, distribution, editorial rules, lessons, interview, ASR, storage, connectors, router (including each free provider and `test_router_diagnose.py`), CLI and `doctor` (`test_ai_mode.py`), the creator workflow (items, versions, approvals, exports, guests, hosted auth, budgets), Buffer scheduling, the feedback loop, the editorial agent, and the MCP server. Most files use `unittest.TestCase` style and run under pytest; `tests/workflow_action_fixtures.py` holds shared API fixtures.

### The live path, minus the network (`tests/test_live_path_smoke.py`)

The agent tests in `test_agent.py` inject fake planners and drafters. This file does the opposite: it runs the real agent graph, the real runtime providers, the real free-provider router and the real OpenAI-compatible adapter, and fakes only the HTTP transport. The fake "model" reads the JSON schema each prompt asks for and answers with a minimal valid instance, so prompt, schema and adapter mismatches fail here before they reach a real key. It checks three things:

1. A run with a Groq key reaches `ready_for_approval`, calls both Groq models and saves the draft as a new version.
2. A rejected key (HTTP 401) fails the run with `ai_key_rejected`, names `GROQ_API_KEY`, never echoes the key, and doesn't retry in a loop.
3. A rate limit (HTTP 429) parks the run as `waiting_for_quota`.

### Agent eval suite (`python -m content_machine eval`)

Recorded model outputs in `evals/cases/` are replayed through the real graph with deterministic checks (grounding, revision policy, stop conditions). CI runs it on every push as a regression gate and uploads the report. `--live` runs the same cases against real providers on your machine. Details: [agent.md](agent.md#evals).

### Documentation-consistency tests (`tests/test_doc_drift.py`)

Pins documentation claims to code and config, so drift fails the suite instead of going unnoticed:

1. The `AGENTS.md` claim "Hard cap of active rules (default: N)" must equal `content_machine.lessons.store.DEFAULT_CAP` (currently 150).
2. Each README council-judge line (Narrative Judge, Punch Judge, Depth Judge, Slop Allergist plus a backticked model id) must match the `models.council` entry in `config.json`.
3. Every `config.json` council model id must appear in the AGENTS.md allowed-models section, sliced so the "Do NOT route to" list can't satisfy the check.
4. The word limit "280" must appear in the three knowledge files, and none of the scanned files may contain the stale 120–250 range.
5. `requirements.txt` must not pin `openai==`.
6. `content_machine/editorial/rules.py` must define `WORD_COUNT_MIN = 120` and `WORD_COUNT_MAX = 280`.

`test_failure_logic_*` tests mutate inline fixtures to prove each guard fires.

### UI (`ui/`, Vitest, 76 files, ~386 tests)

Vitest with `jsdom`, configured in `ui/vite.config.js` (globals on, 15 s test timeout, 4 workers). `src/setupTests.js` loads `@testing-library/jest-dom` and raises Testing Library's `findBy`/`waitFor` timeout to 5 s, because the 1 s default made random tests fail under a full parallel run. Tests cover the API clients, SSE handling, the workflow stages, the agent panel, Buffer, feedback, settings, lessons and guest transfer. No test makes a network call; API clients run against stubbed `fetch`.

## Commands

```bash
# Backend (what CI runs, ~30 s)
python -m pytest tests -q
python -m pytest tests/test_live_path_smoke.py -q    # one file

# Agent evals (offline replay)
python -m content_machine eval

# UI
cd ui
npm ci            # first time
npm test          # = vitest run
npm run build     # production build, as Vercel runs it
```

Measured on 2026-12-07: backend **1,057 passed, 6 skipped**; UI **386 passed in 76 files**.

## CI (`.github/workflows/ci.yml`)

Triggers: pushes to `main`, `fix/**` and `feat/**`, every pull request, a weekly run on Mondays (catches breakage from new dependency releases, since requirements use `>=` floors) and manual dispatch. Dependabot opens update PRs weekly for pip and npm and monthly for GitHub Actions (Tailwind major versions are held back).

| Job | Runtime | Steps |
|---|---|---|
| `backend (3.11)`, `backend (3.13)` | Python matrix | `pip install -r requirements-dev.txt` (requirements plus pytest); `ruff check --select F821,F841` (undefined names, unused variables); `pytest tests -q`; `content_machine eval` with the report uploaded as an artifact |
| `ui` | Node 22 (>= 20.18 is required by jsdom) | `npm ci`; `npm test`; `npm run build` |

No job needs credentials.

## What doesn't exist yet

- **No coverage reporting.**
- **No end-to-end browser tests.** Playwright is only an optional dependency of the LinkedIn browser-session connector.
- **No live-provider job in CI.** The first real-key check is `python -m content_machine doctor --check-keys` on your own machine, which makes one tiny call per configured provider.
- **No load or performance tests.**
