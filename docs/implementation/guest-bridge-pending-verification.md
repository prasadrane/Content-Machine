# Guest bootstrap bridge — implementation pending verification

November 7, 2026. Parent checkpoint totals remain **42/51**. This packet is written and source-reviewed, not accepted.

## Implemented

- Signed session proof: `SupabaseAuthenticator.verify_session` returns the verified principal plus a strict signed top-level boolean `is_anonymous`. Editable metadata and missing/string/integer flags cannot authorize guest bootstrap. Existing principal-only callers remain compatible.
- Mounted `POST /api/workflow/guest/bootstrap`: no browser owner/anonymous fields, verified anonymous session checked before storage, owner matches normal authentication, existing idempotent per-owner examples, commit before acknowledgement. Missing session verifier fails closed. Existing hosted durable-store guard remains in force; this does not mount Postgres or enable guest UI automatically.
- Frontend `ui/src/api/guests.js`: current authenticated session transport, empty request body, normal typed failures. Tests cover current/refreshed tokens, sign-out, refresh failure and no browser ownership claims.
- Recovery regression: restored workspace retains creator edits, historical approval/export, source evidence, profile/source configuration, guest labels and ambiguous legacy data across repeated actual migrations and runtime seed refresh.
- Hosted decision document corrected to distinguish intended product behavior from observed verification; concrete implementation packets and unresolved Postgres connection/schema decisions documented.

## Review and execution state

User requested subagents. Separate backend, frontend and recovery workers reviewed only assigned files and preserved shared changes. Backend added mismatched-owner and real outer-transaction commit/rollback/retry cases. Frontend added refreshed-session and sign-out cases. Recovery added repeat-migration/seed-refresh checks. Whitespace review passed; no runtime success is claimed.

The initial new backend tests were executed before implementation: **7 failed, 6 passed**, including missing `verify_session` and unmounted bootstrap route. Evidence: `.orchestration/controller/direct/guest-bridge-red.txt`.

The post-implementation guarded test request was **not executed**: automatic approval review failed because its usage limit was reached. The tool explicitly classified this as a review failure, not an unsafe-action decision, and prohibited bypass. Subagents did not bypass it. New tests, full required unittest discovery and build remain unrun on this packet. Earlier 737/607 green results precede these changes and do not validate this tree.

## Required next verification

Additional non-browser implementation: explicit hosted config parser and eight fixture tests, normal-app private restart regression, and journaled owner-mapped legacy import module plus eleven tests are written/source-reviewed. Import quarantine preserves synthetic/unknown payloads; historical approval assertions are never converted to approvals. Guest transfer has a proposed archive/copy contract but no implementation. See [non-browser sequence](nonbrowser-completion-plan.md). All new runtime checks remain unrun.

Follow-up delegated review added hosted bootstrap tests proving absent durable factory fails closed without default SQLite, malformed/expired/nonanonymous auth is checked before storage, and frontend concurrent session resolution and explicit refreshed retry remain independent. Private cold-start/restart coverage is also being reviewed in a separate bounded test file. These additions remain unrun under the same review-service block. No parent counts changed.

Prepared command file: `.orchestration/controller/verify-guest-bridge.ps1`. It runs focused backend/auth/guest/recovery tests, focused API/session tests, required guarded unittest discovery and production build, stopping on failure. It writes redacted local logs under controller/direct. Do not check off this packet until failures are repaired and actual results reviewed.

The user may run it manually in PowerShell:

```powershell
& 'C:\Users\mamat\Github\Content-Machine\.orchestration\controller\verify-guest-bridge.ps1'
```

No credentials/live service access, deployment, commit or production migration is part of this packet. Google browser sign-in, durable Postgres mounting, guest transfer and hosted restart recovery remain open.
