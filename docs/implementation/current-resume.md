# Current implementation handoff

Updated November 7, 2026. Continue the existing implementation. The user requested finishing the low hanging fruits before the larger hosted work.

## Active batch

Latest steering: perform remaining non-browser work first and defer all rendered browser verification to one final pass. Hosted config parser, private restart regression and explicit journaled legacy import are written/source-reviewed but untested under the existing approval-review usage block. Guest transfer remains at contract stage; full Postgres services remain unmounted. Owner supplied direct DB host/port/database/user; prepared `.orchestration/controller/set-local-database-password.ps1` for masked password entry into ignored backend env. Password not read; connection not verified; no migration performed. See `nonbrowser-completion-plan.md`. No acceptance count change.

UNVERIFIED latest packet: [guest bootstrap bridge](guest-bridge-pending-verification.md) adds strict signed anonymous session proof, mounted owned bootstrap endpoint, frontend API client, transaction/session regressions and restored-workspace repeat-migration/seed-refresh regression. Three user-requested subagents reviewed separate owned scopes. Initial red tests ran (7 failed/6 passed); post-implementation checks were not executed because automatic approval review failed at its usage limit. Do not use earlier green results as validation of this new tree and do not mark this packet accepted. Run `.orchestration/controller/verify-guest-bridge.ps1` when execution is available, repair failures, then review evidence. C45 remains unresolved for real Postgres connection/schema decisions; parent status remains 42/51.

Latest local completion: [S04–S06](local-fruit-acceptance.md) are accepted: combined quiescent DB-plus-attachments recovery, self-contained WAL snapshots without changing the source journal mode, and real-App remount/resume/exact-copy coverage with no action replay. Full guarded backend pytest passed 737; unittest passed 607; focused App tests passed 3; production build passed (`index-BNgvHT40.js`). Evidence/hashes use `local-fruit-*`. Parent totals remain 42/51: hosted recovery/legacy ownership migration and actual rendered browser acceptance remain open. No live data or credentials were used for this packet.

Latest November 7 follow-up: [local workflow/routing/auth checks](local-routing-auth-verification.md) passed 14 actual HTTP journey checks, direct anonymous Supabase auth with ES256 verification/logout, 39 focused routing tests, 594 full guarded unittest tests and the production build (`index-BNgvHT40.js`). Worker config now has an exact Cloudflare route for `@cf/qwen/qwen3.8-27b`; existing relay defaults remain. Corrected live fixture drafting passed LinkedIn, X and YouTube Shorts; long-form timed out at 30 seconds, so remaining formats/Council and broad acceptance stay open. Initial harness instrumentation errors are invalidated in evidence. Local AI remains off. Browser control is still disabled; hosted Postgres integration and all nine parent gates remain open (42/51).

Setup verification update November 7: local backend/Vite startup and six real HTTP readiness checks passed; temporary processes stopped. One explicitly live `CloudflareWorkersAI` adapter request to `@cf/qwen/qwen3.8-27b` returned HTTP 200, strict source-grounded fixture JSON, 3.235-second latency, 201 input/117 output tokens and 42.2591 neurons. See [verification](setup-readiness-verification.md). No route/model assignments or product code changed; AI remains disabled in local configuration. Browser manual journey, broader editorial evaluation, quota/budgets, actual OAuth and hosted storage remain open. Parent total remains 42/51.

Credential setup update November 7: Supabase Google/anonymous configuration, deployed URL settings and Vercel public variables are prepared (owner reports/screenshots). Ignored worker backend/frontend env files are configured, including the local public key, trusted-local identity and separate development storage. Cloudflare local credentials are saved and token status verified active; free-plan candidate `@cf/qwen/qwen3.8-27b` is identified. See [configuration readiness](integration-configuration.md) and [local setup](local-environment.md). No local application smoke, actual OAuth, Postgres integration or live inference was performed here. AI remains disabled locally; model routing is unchanged. Parent acceptance remains 42/51.

Latest: [three unblocked local tasks](three-local-tasks.md) are completed and checked off: hosted SQLite-fallback guard, owned guest-example list/UI labels, and verified attachment backup/restore rehearsal. Full backend pytest passed 723; required unittest passed 593; affected frontend/real-App tests passed 12; production build passed with `index-D4Qg7Aye.js` and `index-BSGQF9u0.css`. Evidence/source hashes use `three-*` under controller/direct. These are subtasks of C38/C39/C45/C48, whose larger hosted/recovery gates remain open; original checkpoint totals remain 42 accepted, nine pending. Do not count these as three additional parent checkpoints.

Ten more checkpoints are accepted: C25, C30–C36, C42 and C47. See [ten-checkpoint acceptance](ten-checkpoint-acceptance.md), [discovery evidence](c25-review-evidence.md) and [route isolation audit](c47-route-isolation-audit.md). Latest checks: full backend pytest 705 passed; required unittest 575 passed; full frontend 332 passed across 68 files; production build passed with `index-CP3Xd7ZL.js` and `index-BSGQF9u0.css`. Source hashes and logs use the `ten-*` prefix under controller/direct.

All eight format pairs now have normal HTTP generation → explicit acceptance → review → human approval → exact export evidence. Wording proposals carry model/local provenance; model fallback is labeled local cleanup, validates final-format constraints, and never mutates approved work. RSS has safe opt-in process transport plus durable owner/source/URL/revision conditional validators and corrected XML/Atom parsing. A real supervised public RSS retrieval passed. Hosted legacy-route isolation was audited against all 59 actual registrations; unknown API paths correctly return 404.

Nine checkpoints remain: C20, C38, C39, C44, C45, C46, C48, C49 and C50. Next implement the hosted private/guest workspace packets (C38/C39/C45/C46) and remaining recovery work (C48). Browser C20/C44/C49 and release C50 need actual browser/hosted/live evidence. Browser discovery last returned “Local browser use is disabled in Work settings”; do not bypass it. Default RSS networking remains off pending host-specific enablement; the opt-in is `CONTENT_MACHINE_WORKFLOW_DISCOVERY_RSS=1` and explicit injected None disables it.

Preserve all staged/unstaged/untracked changes. No commit, push or deployment was performed. Keep Python checks on the guarded serialized runner. Successful unchanged checks do not need repeating before another source change.

## Checkouts

- Canonical plan is `docs/implementation/parallel-delivery-plan.md` in the main checkout.
- Product changes are in `C:/Users/mamat/Github/Content-Machine/.orchestration/worker`, branch `codex/workflow-implementation`, base `362814e1e0220cad84795be519bde264ead8262e`.
- Preserve staged, unstaged and untracked changes in both checkouts. Product changes remain uncommitted.
- Accepted checkpoints are C00 through C19, C21 through C37, C40 through C43 and C47. Forty-two of 51 are accepted, with nine awaiting requirement-by-requirement acceptance. See [checkpoint status](checkpoint-status.md) and the linked acceptance records for evidence.

## Latest completed fixes

- C21 and C22 passed formal offline acceptance. Added normal-app persistence/seed-refresh, immutable evidence and source-update rollback tests, plus real-App navigation with unsaved Settings and Workflow edits. Combined checks passed 13 backend and 14 frontend tests. Full required unittest regression passed 543 tests. Application source remained unchanged during this acceptance.

- C40 and C41 passed formal offline acceptance. Added real failure-path HTTP/client/UI checks. Focused backend checks passed 30 tests, frontend checks passed 20, and the full required backend unittest regression passed 540. An existing history timestamp test now uses a deterministic clock after a same-millisecond failure was reproduced.

- Mounted owner-scoped operation abandon endpoint with strict explicit confirmation, idempotent terminal outcomes and commit-before-response. HTTP regressions passed 3 tests, including actual deferred commit rollback and late result rejection.
- Authenticated exact downloads now resolve the current workspace access token. Session refresh errors prevent the request. Download/session/client checks passed 19 tests.
- AI panel tracks pending work independently from selected history. Confirmation resets on item/request changes, a racing completion is reported accurately, and snapshot freshness includes item, title, revision, context and artifact. Focused UI checks passed 18 tests.
- Failed sign-out keeps private content hidden, blocks session events reopening it, and offers an explicit retry with a truthful warning. AuthGate checks passed 5 tests. Same-owner refresh preserves edits.
- Required full backend unittest regression passed 536 tests with exit 0, including temporary-directory cleanup. Full backend pytest passed 666 tests. Final isolated frontend regression passed all 302 tests across 63 files.

## Verification record

- Full backend pytest passed, output `.orchestration/controller/direct/lowfruit-backend-pytest.txt`.
- Full backend unittest passed, output `.orchestration/controller/direct/lowfruit-backend-unittest.txt`.
- Final isolated frontend suite passed, output `.orchestration/controller/direct/lowfruit-frontend-final.txt`. An earlier diagnostic run found two outdated history-only review fixtures. Those were updated to the owned operation snapshot contract, with additional mismatched-review and cross-item rejection tests.
- Final exact-source production build passed, recorded in `.orchestration/controller/direct/lowfruit-production-build-final.txt`. Bundles are `index-CAXS6Uz6.js` and `index-BXIPPqk-.css`. Only integrator writes `ui/dist`.
- Relevant source hashes are in `.orchestration/controller/direct/lowfruit-source-hashes.json`. `git diff --check` passed.
- Current browser computer access is disabled in Work settings. Rendered desktop/mobile checks remain unverified.
- All three workers have completed their assigned small fixes. Reuse them for bounded work when needed.
- Tracker reconciliation and focused acceptance completed C13, C18, C23, C29 and C37. Their full criteria are mapped in the five-task acceptance record. The full checklist records every checkpoint's present status.
- Credential requirements and configuration status are in `docs/implementation/integration-configuration.md` in the main checkout. No secret values were requested in chat.

## Earlier implementation already present

Manual four-stage workflow, saved work, exact approval/export, settings, owned preferences, discovery attachment, history, dictation recovery, immutable editorial snapshots, committed AI operation lifecycle, all eight drafting formats, Council advice and explicit proposal acceptance are written. Generation/review use injected providers or the server opt-in `CONTENT_MACHINE_WORKFLOW_AI=1` with the existing configured model router. Failures preserve drafts and do not replay unrelated seed output.

Hosted legacy routes are blocked before handler execution. The Vercel entry no longer creates shared demo state. Editorial briefing, synthesis, humanization, Council and distribution failures are explicit. Cloudflare adapter and bootstrap have offline coverage. Compatible npm dependency updates reported zero audit vulnerabilities at the last check.

## Larger remaining gates

- Hosted Postgres repository is partial and unmounted. Scripted connection tests passed 12, but no real PostgreSQL/RLS/concurrency verification exists. Local Docker engine and psycopg were unavailable. Draft JSONB schema has an unresolved input-domain mismatch for NUL/unpaired surrogate text.
- Supabase JWT verifier and browser SDK/gate exist. Browser main/client are connected, but backend hosted auth plus durable repository wiring remains pending.
- Guest examples and verified proof contracts exist offline. Guest bootstrap route, normal list labels and lineage-preserving explicit transfer remain pending.
- Live RSS stays disabled pending independent transport/security acceptance.
- Cloudflare exact candidate routing and three corrected fixture formats passed. Broad formats/Council acceptance, final model assignments, per-operation provider metadata and quota/budget verification remain pending after a long-form timeout; see latest follow-up above.
- SQLite and attachment recovery now compose into a verified quiescent local bundle; 33 focused recovery tests pass, including standalone WAL snapshots. Explicit legacy ownership migration and hosted/PITR recovery remain open. See S04–S06 evidence above.
- Full accessibility/responsive/browser navigation acceptance, exact-tree checkpoint review and release review remain pending.

## Test safety and commands

Every Python check must use the production-storage guard through the serialized wrapper. Never touch real `.content_machine` storage or credentials in offline tests.

Python is `C:/Users/mamat/AppData/Local/Microsoft/WindowsApps/PythonSoftwareFoundation.Python.3.11_qbz5n2kfra8p0/python.exe`. Wrapper is `C:/Users/mamat/Github/Content-Machine/.orchestration/controller/batch-test-runner.py`. Executable calls require `sandbox_permissions=require_escalated` in this session.

Backend arguments are `--kind backend --worker integrator -- -m pytest tests -q` or `-m unittest discover -s tests`. Frontend arguments are `--kind frontend --worker integrator -- --pool=forks --maxWorkers=1 --no-file-parallelism --testTimeout=60000`. Keep isolation enabled.

Pinned Node is `C:/Users/mamat/AppData/Local/Temp/content-machine-node22/node_modules/node/bin/node.exe`. Build with `node_modules/vite/bin/vite.js build` from worker `ui`.

The codebase graph excludes `.orchestration/worker`. Exact source reads are required there, even after checking graph coverage.

Update 2026-11-08: C20 and C44 accepted via headless Chromium (see workflow-ui-verification.md). Accepted 44/51; open C38,C39,C45,C46,C48,C49,C50. Full backend 838 passed, frontend 354 passed, build index-jRoiFZlU.js. Run tests via batch-test-runner from PowerShell.

Update 2026-11-08 (b): hosted checkpoints accepted, 49/51. Open C49, C50. Live PG suites run directly with CONTENT_MACHINE_LIVE_POSTGRES=1.
