# Content Machine — Project Review (2026-11-28)

Method: 5 parallel read-only Sonnet reviewers (LLM pipeline · API/storage/connectors security · feature subsystems · React UI · tests/docs/hygiene), then main-thread verification of every top finding against code. Test suites run locally.

> **Scope caveat — read first.** This checkout's `main` (34405a5) is **21 commits behind `origin/main`** (0bb04a9, the production hosted-workflow app: +16k lines, 181 files, new `content_machine/workflow/`). The review covers local `main`. The "Still on origin/main?" column below was checked with `git show origin/main:<file>`. `content_machine/workflow/` was **not** reviewed here. Run `git pull` before acting on anything.

## Snapshot

| Item | Value |
| --- | --- |
| What | Local-first AI editorial engine: Oracle (feed → scored ideas) → Writer's Council (4 LLM judges + revise) → Humanize → Distribute (platform variants), with governed Lessons, Profile, Interview, ASR, Imaging |
| Stack | Python 3.11/3.12 FastAPI monolith + SQLite; React 18/Vite/Tailwind SPA; Vercel serverless demo |
| Size | backend ~8.1k LOC, UI ~5.9k LOC, tests ~7.5k (py) + ~1.7k (js) |
| Backend tests | **375 passed** (pytest, 59 s, Python 3.11.9) |
| UI tests | **132 passed**, 34 files (vitest, 247 s — 150 s is per-file worker startup) |
| Slice grades | LLM pipeline B- · API/security C+ · feature subsystems C+ · UI B- · tests/docs B- |

## Top findings (verified)

| # | Sev | Where | Finding | Still on origin/main? |
| --- | --- | --- | --- | --- |
| 1 | High | [knowledge/provider.py:29](../../content_machine/knowledge/provider.py) → [storage/paths.py:62](../../content_machine/storage/paths.py) | **Profile edits silently reverted.** Every prompt-time read of the voice guide calls `sync_seed`, which copies the repo seed over the runtime file that `ProfileManager.update_profile` just wrote ([profile/manager.py:263](../../content_machine/profile/manager.py)). The UI shows the edit; prompts never use it (except in DEMO/dev mode). The `.bak` is overwritten on the next drift. | Yes |
| 2 | High | [knowledge/provider.py:80-85](../../content_machine/knowledge/provider.py) | **Human-rejected seed rules are re-activated** on every context read: `ON CONFLICT(rule_text) DO UPDATE SET status='active'`. This bypasses `approve()` and the active-rule cap. | Yes |
| 3 | High | [lessons/store.py:57](../../content_machine/lessons/store.py) | **Conflict detection is random across processes.** `DefaultEmbedder` uses builtin `hash()` (salted per process), so embeddings persisted in the DB don't match new ones. The API builds a store per request. | Yes |
| 4 | High | [lessons/store.py:204-216](../../content_machine/lessons/store.py) | `approve()` has no status or cap guard. It can approve rejected or nonexistent ids and exceed the cap. Agent-reported, not re-verified: a duplicate `rule_text` raises an uncaught `IntegrityError` (500). | Yes |
| 5 | High (local) | [api/app.py:317-336](../../content_machine/api/app.py), [connectors/rss.py:216](../../content_machine/connectors/rss.py) | **SSRF + no auth + CORS `*`.** `rss_urls` are fetched server-side with no scheme or private-IP check. Any web page you visit can call `127.0.0.1:8080` (CORS `*`) to probe your LAN, overwrite the profile, or burn LLM quota. `linkedin_public` opens arbitrary http(s) URLs in Chromium. `GET /api/oracle/scan-stream` bypasses the POST-only rate limiter ([rate_limit.py:21](../../content_machine/api/rate_limit.py)). | Code yes. **Neutralized in hosted prod**: `LegacyBoundaryMiddleware` returns 410 for all legacy `/api/*`. Still live for local `serve`. |
| 6 | High | [router/base.py:44-66](../../content_machine/router/base.py) | `EndpointHealth` deque is shared across judge threads with no lock. A `record()` during `recent_stats()` can raise "deque mutated during iteration". That call sits outside the failover `try`, and `score_one` only catches `AllRoutesFailed`, so it aborts the council. | Yes (no `Lock`) |
| 7 | High | [oracle/oracle.py:226](../../content_machine/oracle/oracle.py), [schemas.py:32](../../content_machine/schemas.py) | **One bad item kills the whole scan.** There is no try/except around `score_item`. `composite` has `ge=0`, but the prompt subtracts a 0.50 penalty, so a negative value fails validation, becomes `AllRoutesFailed`, and the run dies. Fix: clamp or recompute composite in code and skip per item. | Yes |
| 8 | Med | [router/messages_adapter.py:67](../../content_machine/router/messages_adapter.py) | The Anthropic client is built with no `timeout`, so the SDK default is about 600 s plus retries. A hung relay pins a judge thread for minutes. | Yes |
| 9 | Med | [council/obfuscate.py:13](../../content_machine/council/obfuscate.py) | `\b(qwen\|…)\b` does **not** match `qwen3.8-max` (the configured writer), because there is no `\b` between `n` and `3`. The model fingerprint reaches the judges. It also misses sonnet/opus/haiku/grok/kimi. | Yes |
| 10 | Med | [humanize/constants.py:71](../../content_machine/humanize/constants.py) | `\s*—\s*` swallows newlines, which merges em-dash bullets and paragraphs. The `--` rule rewrites shell flags (`npm test -- --watch`). Agent-reported: word swaps break technical terms ("test harness" → "test use", "realm" → "domain"). | Yes |
| 11 | Med | [api/app.py:334](../../content_machine/api/app.py) | If `LINKEDIN_LI_AT` is set in the environment, **every** scan silently adds a LinkedIn feed connector (`elif req.include_linkedin_feed or li_cookie`). The `li_at` cookie is also accepted as a GET query parameter, so it can land in access logs. | Yes |
| 12 | Med | [__main__.py:136-139](../../content_machine/__main__.py) | CLI `oracle --linkedin` is a no-op. The loop computes `profile` but never appends a connector. | Yes |
| 13 | Med | [interview/engine.py:228](../../content_machine/interview/engine.py) | Path traversal: `home_root()/"projects"/spike_id` with unvalidated `spike_id`. | **Fixed** on origin/main (`project_dir` + `is_relative_to`) |
| 14 | Med | [ui/src/api/sse.js](../../ui/src/api/sse.js) | The scan can't be cancelled (no `AbortController` anywhere in the UI). A stream that ends without `complete` is treated as success. `dispatch()` runs inside the JSON-parse `try`, so handler bugs show up as "parse errors". | File changed; still no `signal` |
| 15 | Med | CandidateCard.jsx:126,202 · ArchiveView.jsx:153 · InterviewModal.jsx:162 | Feed and LLM URLs go into `href` with no http(s) check (React 18 still renders `javascript:` URLs). | Not checked |

### Secondary findings (agent-reported, spot-checked where noted)
- **Router:** if all routes are over the latency cap, they are all skipped and the call fails with no attempt made ([base.py:121](../../content_machine/router/base.py)). Every 400 on the parse path triggers the plain-JSON fallback, including context-overflow. Gemini 401/403 is classified as ModelError, while the messages adapter treats them as ProviderError.
- **Council:** an unguarded `revise()` or resample failure throws away the best draft so far. The margin band ignores `council_gate_mode`. `required_actions` has `min_length=1`, so a perfect judge must invent actions. The final draft is sanitized *after* judging and never persisted.
- **Oracle:** feed body goes into the prompt uncapped and undelimited (prompt-injection path, ×3 samples). The LLM's `composite` is trusted, not recomputed. Items with an empty URL collapse into one. `max_items` is applied before the cache filter. The `c\+\+\b` regex can never match.
- **Config:** `council_gate_mode` is not a `Literal`. `council_max_iterations=0` causes a TypeError. `DEMO_MODE=1` without a Gemini key silently stays on the relay.
- **API:** no `max_length` on draft/anchor/text and no caps on list or `limit` inputs. `/api/interview/transcribe` is `async def` running a blocking subprocess with no timeout or upload size cap, so it freezes the server. A new SQLite connection plus a full `init_db` backfill runs on every request, connections are never closed, and WAL is off. Upstream error text is echoed to clients. Demo replay catches every `Exception`, which masks real bugs. `app.py` is 1,170 lines with duplicated oracle candidate-building.
- **Features:** distribution grounding is prompt-only (only imaging checks numbers). The imaging number check gives false positives on ranges and thousands separators. One bad row aborts the whole imageprompts batch. The xlsx round-trip through openpyxl drops charts and images. The profile headline regex splits "Full-Stack" into "Full". The interview fallback draft is unflagged.
- **UI:** stale closure in `useVoiceRecording` (a stop clicked during the `getUserMedia` await is lost). Distribute and archive fetches have no request-id guard, so out-of-order responses can win. `transcribeAudio` uses a raw `fetch` (violates the "no fetch outside client" rule). `fetchJson` turns FastAPI 422 details into "[object Object]".

## Corrections to ARCHITECTURE.md
- §10/§17 say connector `requests` calls have no timeouts. **Wrong:** rss/github 30 s, linkedin 25 s, session 10 s. The real gap is the `subprocess.run` in [asr/batch.py:62](../../content_machine/asr/batch.py).
- The stated test counts are stale (next section).

## Tests, docs, CI
- **Counts drift:** README/ARCHITECTURE say 396 backend and 86 UI tests. Actual: 375 and 132. AGENTS.md still says "129+" and "57+".
- **False green:** AGENTS.md:131/252 mandate `python -m unittest discover -s tests`. That runs **0 tests** in the pytest-style files (test_bootstrap, test_cli, test_router, …) and still prints OK. Only pytest is trustworthy.
- **Isolation:** there is no `conftest.py`. `CONTENT_MACHINE_HOME` is set at import time in 3 files and never restored. An autouse `tmp_path` fixture would make isolation structural.
- **Thin negative paths:** test_router has 0 `raises` assertions. test_lessons has 10 assertions in 226 lines. There are no tests for the embedder stability, approve guards, or provider re-activation bugs above.
- **Stale docs:** the AGENTS.md module tree is missing about 16 modules (gemini, imaging, interview, profile, editorial, bootstrap, …), and its CLI list misses `humanize`, `idea-bank`, `imageprompts`.
- **CI gaps:** no `vite build` job, no lint/type check, no pip/npm audit. Python 3.11 in CI vs `.python-version` 3.12. pytest is not in any requirements file. `anthropic==1.4.0` is pinned exactly while everything else uses `>=`. `ui/dist` is committed even though Vercel builds it.

## In-flight work and sensitive content
- `.orchestration/worker` is a git worktree on `codex/workflow-implementation`, now fast-forwarded into `origin/main` and live in production (per the gitignored NOTES.md). Open items there: Google sign-in, C49 accessibility, export download untested, budget lease migration, Gemini limits unverified.
- **Do not commit `docs/implementation/` as-is.** `nonbrowser-completion-plan.md` contains the real Supabase project ref and DB host details, and about 8 files contain absolute local user paths. The uncommitted `.gitignore` change (`/.orchestration/`) is fine.

## Strengths worth keeping
- A clean two-layer failover model (ProviderError → next route, ModelError → next model) with an explicit attempt log.
- Gate math isolated in `gate.py`/`normalize.py`, with correct band edges and a zero-std guard. Calibration is honest (raw gate until n ≥ 30).
- The approval gate binds {itemId, version, text, slug} exactly and re-locks on edit. The council and distribute hooks flag stale results instead of overwriting them.
- SQL is parameterized everywhere, there is no `shell=True`, and secrets are referenced by env-var name only.
- An offline, behavior-focused test suite with doc-drift guards and mutation-proof tests. ARCHITECTURE.md is unusually candid and evidence-linked.

## Suggested order of work (after `git pull`)
1. Knowledge and lessons integrity (#1–#4): seed sync only on seed change, `DO NOTHING` on conflict, a stable hash (`zlib.crc32`), and guarded `approve()`. Add a regression test for each.
2. Pipeline robustness (#6–#9): a lock in `EndpointHealth`, per-item try plus composite clamp in the oracle, a client timeout, and the obfuscation regex.
3. Local-server hardening (#5, #11): restrict CORS to the UI origin, block private IPs in feed fetches, and make the env cookie opt-in.
4. Docs and CI: fix the test counts, replace `unittest` with `pytest` in AGENTS.md, add a `conftest.py` and a `vite build` job.
5. Review `content_machine/workflow/`, which this pass did not cover.

## Fix pass (branch `fix/review-2026-11-28`)

Pulled `main` to `0bb04a9` first. Five parallel Sonnet fixers worked on separate files; the main thread reviewed every diff. On 2026-12-11 the branch was rebased onto `main` `499cc19` (67 commits later). Where `main` had already fixed the same finding, its version was kept: #3 (`blake2b` stable hash, #30), #12 (`oracle --linkedin`, #9), the CI matrix and UI build step, and the pytest guidance in AGENTS.md and `docs/testing.md` (#47).

| # | Status | Change |
| --- | --- | --- |
| 1 | Fixed | `sync_seed` records the seed sha256 in a `<file>.seed-sha256` sidecar and re-copies only when the seed itself changed. Runtime profile edits survive prompt-time reads. |
| 2 | Fixed | Seed rule upsert is `ON CONFLICT DO NOTHING`. Rejected or pending seed rules stay excluded. One normalised dedup key. |
| 3 | Fixed upstream | `main` #30 uses a `blake2b` bucket hash and re-embeds stored `rule_text`; this branch keeps that version. |
| 4 | Fixed | `approve()` is an atomic pending→active update that respects the cap. `RuleNotFound` / `InvalidRuleTransition` / `RuleCapExceeded` map to API 404/409 and a CLI non-zero exit. A duplicate propose returns a conflict instead of a 500. |
| 5 | Fixed | CORS is limited to the local UI origins (override with `CONTENT_MACHINE_CORS_ORIGINS`). `validate_feed_url` checks scheme and resolved IP, re-checks every redirect hop, rejects unresolvable hosts, and returns 422 on the API. LinkedIn public URLs must be on linkedin.com. |
| 6 | Fixed | `EndpointHealth` and health creation are locked. One judge's unexpected error becomes a failed-judge note. An all-slow route set still tries the fastest route. |
| 7 | Fixed | Failures are handled per item in the Oracle. The composite is recomputed in code (prompt formula, clamped). Partial sample failures are tolerated. |
| 8 | Fixed | Relay client `timeout=120 s`, `max_retries=1`. The request is re-sent only on `BadRequestError`. The plain-JSON fallback no longer fires for context-length or refusal 400s. |
| 9 | Fixed | Obfuscation uses prefix patterns (`qwen3.8-max`, `gemini-2.5-flash`, `claude-sonnet-*`). |
| 10 | Fixed | The em-dash rule keeps newlines and skips code spans and fences. `harness`, `realm` and `beacon` are no longer rewritten. |
| 11 | Fixed | The env `LINKEDIN_LI_AT` no longer adds a feed connector. The GET `linkedin_li_at` query param is removed. |
| 12 | Fixed upstream | `main` #9 restored the append; this branch adds a clean CLI error (exit 1) when the connector rejects its input. |
| 14 | Fixed | `streamSSE` takes an AbortSignal, rejects a truncated stream or an `error` event, and lets handler errors propagate. There is a Stop scan button, and the scan aborts on unmount. |
| 15 | Fixed | `safeHttpUrl()` is used at all 4 feed-link sites. |
| Docs/CI | Fixed (partly upstream) | `main` already moved AGENTS.md to pytest, dropped pinned test counts, and runs CI on Python 3.11/3.13 with a UI build. This branch adds: the ARCHITECTURE timeout correction and hosted 410 note, the full CLI subcommand list, `requirements-dev.txt` for the CI install, and a DNS fake in `tests/conftest.py` so the suite stays offline. |

Verification:
- Backend: 987 passed and 6 skipped. `test_hosted_migrate` fails under Git Bash because `whoami /user` is unavailable; it passes from PowerShell.
- UI: 386 passed in 74 files, after `npm ci` installed `@supabase/supabase-js` from the pulled lockfile.
- `vite build`: OK, and the tracked `ui/dist` was rebuilt.
- test_doc_drift: 12/12.

Not addressed (the secondary list above): the transcribe endpoint blocking the event loop, input size caps, the per-request SQLite connection plus `init_db`, distribution grounding checks, imaging number-check precision, and a `workflow/` review. Remaining SSRF caveat: DNS rebinding between validation and fetch.
