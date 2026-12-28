# Deployment

Content Machine ships in two distinct deployment models:

- **A — Local self-hosted**: the FastAPI backend (which also serves the built UI) on your own machine, backed by durable state in `~/.content_machine` and your own model relay credentials.
- **B — Vercel**: hosted workspaces at `https://content-creator-machine.vercel.app`, either open to everyone or behind login, backed by PostgreSQL.

Section A was last updated against the repository on 2026-12-07 and section B on 2026-12-26.

## A. Local self-hosted deployment

### Prerequisites

- **Python.** 3.11 or newer. CI tests 3.11 and 3.13; `.python-version` declares `3.12`.
- **Node.js.** CI uses Node 22 for the UI; a comment in `.github/workflows/ci.yml` records Node >= 20.18 as a hard floor (jsdom/undici require `markAsUncloneable`). Use 22.
- Optional, only for the authenticated LinkedIn browser-session connector: `pip install "playwright>=1.40" && playwright install chromium` (deliberately commented out of `requirements.txt`; the production code imports it lazily).

### Setup

The quickest path is `./scripts/setup.sh` (macOS, Linux, WSL) or `scripts\setup.ps1` (Windows): it creates `.venv`, installs dependencies, copies `.env.example` to `.env`, builds the UI if npm is present and runs `doctor`. The manual steps:

```powershell
# from the repository root
python -m venv .venv
.venv\Scripts\activate            # Windows; source .venv/bin/activate on POSIX
pip install -r requirements.txt

copy .env.example .env            # then fill in values (see Configuration below)

npm --prefix ui install
npm --prefix ui run build         # emits ui/dist
```

### Run

```powershell
python -m content_machine doctor                # Python, .env, AI provider, Workflow tab, UI build
python -m content_machine doctor --check-keys   # one tiny call per configured free provider
python -m content_machine serve --port 8080
```

For a local run `serve` fills in the Workflow defaults you would otherwise set by hand: `CONTENT_MACHINE_WORKFLOW_MODE=trusted_local` (loopback requests only; refused on hosted deployments), `CONTENT_MACHINE_LOCAL_OWNER_ID=local-owner`, and `CONTENT_MACHINE_WORKFLOW_AI=1` when an AI provider is configured. Values already in `.env` win.

Notes verified in source:

- The `serve` subcommand wraps `uvicorn.run("content_machine.api.app:app", ...)`. Its argparse defaults are `--host 127.0.0.1` and `--port 8080`, matching the Vite dev proxy. If you run on a different port, keep it consistent with `BACKEND_PORT` in dev mode.
- `--reload` is available for development.
- After `npm run build`, the same process serves the UI: `content_machine/api/app.py` mounts `/assets` from `ui/dist` and has a catch-all route returning `ui/dist/index.html` for SPA routing, both guarded on `ui/dist` existing. Without a build you get the API only.
- Open `http://localhost:8080`.

### Development mode (hot reload)

Two processes, per the README:

```powershell
python -m uvicorn content_machine.api.app:app --port 8080
npm --prefix ui run dev
```

`ui/vite.config.js` defines the dev server: port `PORT` (default **5174**, `strictPort: false` so it falls through when busy) and a `/api` proxy to `http://127.0.0.1:${BACKEND_PORT || 8080}` with 600-second connect/proxy timeouts (long LLM calls). Set `PORT` / `BACKEND_PORT` in the environment only if the defaults collide.

### Configuration

`config.json` (repo root) holds routing, model, and threshold settings and is loaded by `content_machine/config.py`. It never holds secrets; routes reference environment variables by name. Secrets live in `.env` (git-ignored), loaded via `python-dotenv`. Variable names from `.env.example` only — never commit or share values:

| Name | Purpose |
|---|---|
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN` | Free-tier providers; any one is enough, more give fallback. |
| `<PROVIDER>_MODEL_STRONG`, `<PROVIDER>_MODEL_FAST` | Override a provider's default models (Groq, Gemini, OpenRouter) |
| `CONTENT_MACHINE_AI` | `auto` (default: free providers first, relay last), `free`, or `relay` |
| `CONTENT_MACHINE_AI_PROVIDERS` | Free-provider order, for example `groq,gemini` |
| `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN` | Optional Anthropic-Messages-protocol relay, used as the last fallback |
| `CONTENT_MACHINE_WORKFLOW_MODE`, `CONTENT_MACHINE_LOCAL_OWNER_ID`, `CONTENT_MACHINE_WORKFLOW_AI` | Workflow tab access and AI; `serve` sets local defaults (see Run) |
| `BUFFER_API_KEY` | Optional Buffer personal API key for scheduling approved posts (local only) |
| `DEMO_MODE` | Demo-behavior switch; leave unset |
| `CONTENT_MACHINE_HOME` | Storage root override; default `~/.content_machine` |
| `GITHUB_PAT` | GitHub connector token (optional) |
| `LINKEDIN_LI_AT` | LinkedIn `li_at` session cookie (optional) |
| `PORT`, `BACKEND_PORT` | Vite dev-server port and its proxy target (dev only) |

State layout under the storage root: `knowledge/` (runtime copies of repo `knowledge/*.md` seeds, refreshed on `ensure_tree`), `archive/`, and `projects/<slug>/` with `iterations/` and `distribution/` subdirectories, plus the SQLite database that is the source of truth for governed lesson rules once seeded.

## B. Vercel (hosted)

`api/index.py` always runs in hosted mode: only `/api/workflow/*`, `/api/health` and `/api/meta` are served, and every workspace request needs a verified owner. Older single-user APIs return 410. There are two ways to establish the owner.

| | Open access (no login) | Login |
|---|---|---|
| Server setting | `CONTENT_MACHINE_ACCESS_MODE=open` | unset |
| UI build setting | `VITE_WORKSPACE_MODE=open` | `VITE_WORKSPACE_MODE=hosted` |
| Identity | Random owner id in a token the server signs | Supabase Google or guest session |
| Database | Neon, via `DATABASE_URL_UNPOOLED` | Supabase, via `CONTENT_MACHINE_DATABASE_URL` and `CONTENT_MACHINE_DATABASE_MODE` |
| Also needs | `CONTENT_MACHINE_SESSION_SECRET` | `SUPABASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` |

Set the server and UI modes together. AI needs `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN` and/or `GEMINI_API_KEY`.

### Open access

- Each browser gets a private workspace. Its token lives in `localStorage`, so clearing site data or changing device starts a new workspace.
- Tokens last one year. Changing `CONTENT_MACHINE_SESSION_SECRET` makes every existing workspace unreachable.
- AI is limited by the shared daily pools (`CONTENT_MACHINE_GUEST_AI_*` in `workflow/provider_execution.py`). There is no per-visitor share, so one busy visitor can use the whole day's pool.
- With only Cloudflare configured, the default pool covers about 7 AI requests a day for all visitors together (9,000,000 divided by 1,200,000 reserved per call). Adding `GEMINI_API_KEY` adds up to 100 a day as a fallback.
- `CONTENT_MACHINE_AI_PROVIDERS=gemini,cloudflare_workers_ai` tries Gemini first and keeps Cloudflare as the backup. The live app uses this because Cloudflare often hit its time limit.
- Set `CONTENT_MACHINE_WORKFLOW_DISCOVERY_RSS=1`, or "Find ideas" stays unavailable and the starter feeds do nothing.
- `api/rate_limit.py` allows 10 POST requests per address per minute, per server instance. Agent steps have their own allowance of 30.
- `CONTENT_MACHINE_AGENT_HOSTED=1` offers agent runs. Install their tables first (below). `CONTENT_MACHINE_AGENT_DAILY_RUNS` (default 3) limits runs for the whole site per UTC day.

### Set up Neon

1. In Vercel, open the project's **Storage** tab, create a Neon database and connect it to the project. This adds `DATABASE_URL_UNPOOLED`. Use that direct address; the pooled one is refused.
2. In a private shell, set `CONTENT_MACHINE_ACCESS_MODE=open`, `CONTENT_MACHINE_SESSION_SECRET` and `DATABASE_URL_UNPOOLED`, then run the migration once (from PowerShell on Windows):

```powershell
python tools/hosted_migrate.py check
python tools/hosted_migrate.py apply --backup C:\private\new-backup.json
```

`apply` first runs `supabase/neon/prelude.sql`, which supplies the roles and `auth.uid()` function that Supabase would provide, then installs the unchanged foundation migration. The app never creates tables at startup.

To offer agent runs, add their tables in a separate `agent` schema. This only adds, can be repeated, and leaves the foundation tables alone:

```powershell
python tools/hosted_agent_migrate.py check
python tools/hosted_agent_migrate.py apply
```

### Deployment workflow

The Vercel project is linked to GitHub: pushes to a branch create preview deployments.

## Rollback

Nothing in this repository implements rollback (no release scripts, no versioned artifact storage, no migration-down tooling). The available mechanism is the Vercel platform's own deployment history: promoting a previous production deployment back to production is instant, and it restores that deployment's code and function configuration. Database contents are not rolled back. For local deployments, rollback is ordinary git plus re-running the build.
