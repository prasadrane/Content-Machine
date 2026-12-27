# Reviewed implementation state and parallel delivery plan

November 7 execution update: [remaining delivery plan](remaining-delivery-plan.md) defines the current seven-batch order and usage-efficient verification rules. Its active batch supersedes the historical worker-dispatch sequence below; checkpoint requirements and acceptance gates remain unchanged.

Current unverified packet: [guest-bootstrap bridge and repeat-migration checks](guest-bridge-pending-verification.md). Source reviewed by separate backend/frontend/recovery subagents; post-change execution blocked by approval-review usage failure. Verify with prepared guarded command script before any acceptance. Parent totals stay 42/51.

Latest local completion: [S04–S06](local-fruit-acceptance.md) finish combined quiescent DB/attachment recovery, self-contained WAL snapshots and App remount/approval/exact-copy coverage. Full backend checks passed 737 pytest and 607 unittest; focused App checks passed 3; production build passed. Parent totals remain 42/51; legacy ownership migration, hosted recovery and rendered browser acceptance remain open.

Latest follow-up: [local workflow/routing/auth verification](local-routing-auth-verification.md) records passing local HTTP approval/export, explicit candidate routing, direct anonymous ES256 auth/logout, 39 focused tests, 594 unittest tests and production build. Three corrected live format fixtures passed; long-form timed out, so broader provider/hosted/browser gates remain open. No parent totals changed.

November 7 credential readiness: Supabase/Google/anonymous and Vercel frontend configuration is prepared; local worker env files include the public Supabase key and server-only relay/Cloudflare credentials. Cloudflare token verification succeeded. See [setup completion record](integration-configuration.md) for observed versus owner-reported evidence and remaining live gates. AI routing is unchanged; hosted database credentials/integration and live provider evaluation remain pending. Parent total stays 42/51.

Subsequent setup verification: local startup and six HTTP checks passed; one real Qwen3.8-27B adapter extraction passed strict fixture/schema checks with latency and usage recorded. See [verification](setup-readiness-verification.md). This does not complete broader editorial, budget/quota, rendered browser or hosted acceptance; routing remains unchanged.

Updated November 6, 2026. This plan uses Codex workers following the user's change of implementer. The older Freebuff handoff remains historical context. This document governs the next dispatch and review sequence.

Current execution and verification status is in [the implementation handoff](current-resume.md). That handoff supersedes the interrupted-source status below. Wave 0 repairs, AI operations and much of Waves 1 through 3 are implemented. Hosted integration remains partial. Current checks passed 536 backend unittest cases, 666 backend pytest cases and 302 frontend tests across 63 files.

## Workspace and acceptance

- Product work is in `C:/Users/mamat/Github/Content-Machine/.orchestration/worker`, branch `codex/workflow-implementation`, based on `362814e1e0220cad84795be519bde264ead8262e`.
- Main-checkout planning changes and worker-checkout product changes are separate working trees. Preserve staged, unstaged and untracked files in both.
- C00–C19, C21–C37, C40–C43 and C47 have recorded acceptance. Nine checkpoints await final acceptance. See the ten-checkpoint acceptance record for current source hashes, full suites and the separate browser/hosted limitations. [Checkpoint status](checkpoint-status.md) lists every task. The [C21/C22 acceptance record](c21-c22-acceptance.md) and [C40/C41 acceptance record](c40-c41-acceptance.md) map requirements to current evidence.
- Cloudflare F01–F04 and hosted H01–H07 are child packets. Track their completion under the corresponding parent checkpoint to avoid double-counting.
- All product work after the base commit is currently uncommitted. Acceptance must identify exact source hashes or a reviewed commit.
- The three active workers hit the account usage limit during this review. Their interrupted tasks need an audit before resuming.

## Reviewed work

| Area | Current source state | Verification and remaining gate |
| --- | --- | --- |
| C10 action API | History, explicit review skip, approval, restore, adaptation and exact export are mounted | Independent 29 action/item tests passed. Full backend previously passed 379 cases. |
| C11–C12 identity and transport | Canonical platforms and icons, request-key validation and binary download client implemented | Independent icon/identity run passed 23 tests. Workflow/shared API run passed 14. |
| C13–C19 manual workflow | Saved work, platform selection, four stages, manual drafting, explicit consent, copy/download and persistent tab state implemented | State/digest run passed 29. Browser created, saved, skipped review, approved and resumed a real disposable record. Exact HTTP export bytes/digest/filename matched. Final current-tree suite and build remain required. |
| C21–C22 Settings | Owned blank factual profile and editable RSS/Atom source records, CAS and idempotent mutations, Settings UI | Focused worker checks passed 5 backend and 8 frontend/API cases. Real-app route and upgrade checks are integrated. |
| C23–C24 Lessons | Owned preference activation, pending suggestions, conflicts, cap, immutable history and explicit legacy mapping | Focused checks passed 9 backend and 9 frontend cases. AI-context consumption awaits writing integration. |
| C25–C26 discovery | Owned enabled-source seam, truthful unavailable/partial states, source attachment and removal preserving notes | Central discovery HTTP checks passed 12 and UI integration checks passed 12. Real network fetching remains disabled. |
| C27–C28 dictation | Field controls and session tokens implemented. Shared hook recovery rewrite is partial | Hook tests and persistent recovery UI must be reviewed together. |
| C29 context | Immutable owned editorial snapshot and explicit provider context seam written | Interrupted before parent acceptance. Recheck tests, legacy callers and operation persistence design. |
| C43 and C44 portions | Decorative emoji cleanup, three nav destinations, history panel and restore handler implemented | Targeted icon checks passed 2. Restore/history/race suites passed 11. Browser URLs and keyboard/mobile review remain open. |
| RSS transport | Public-address pinning prototype and offline tests written | Process supervisor implementation is missing. Keep default live discovery disabled until completion and independent security review. |

Evidence above comes from specific runs during this session and does not substitute for the current-tree gate. A previous full frontend run passed 208 cases and timed out in one Oracle test. That test subsequently passed in the four-file, 24-test targeted run with a 60-second test timeout.

Fresh parent-review results on the interrupted tree follow.

- Completed backend modules passed 52 tests covering context, support integration, settings, preferences, discovery and the RSS prototype. The unfinished process test was deliberately excluded from this narrower diagnostic run after its collection failure was recorded.
- The selected UI integration suites passed 100 tests and failed one speech-recognition cleanup test, across 22 files. This run includes workflow, settings, preferences, discovery clients, voice and navigation.
- Including `test_workflow_safe_rss_process.py` fails backend collection because its imported supervisor module is absent.
- The current tree therefore has outstanding failures and is not ready for release acceptance.
- Complete raw outputs are in `.orchestration/controller/direct/review-backend.txt`, `review-complete-backend.txt` and `review-frontend.txt`.

## Actionable review findings

### R1 — Backend collection fails on interrupted RSS process work

Priority P1. `tests/test_workflow_safe_rss_process.py:11` imports `content_machine.workflow.safe_rss_process`, but that module does not exist. The current review command fails during collection before executing the selected backend checks. Normal full discovery will encounter the same import.

Required outcome. Finish the supervisor and its contract tests in the first repair batch, or deliberately defer the unfinished feature by reverting only its newly introduced orphan test after preserving the proposed contract in the task packet. Acceptance requires ordinary test discovery to pass. Leaving a broken test in the product tree is unacceptable.

### R2 — Successful delayed transcripts have no workflow recovery surface

Priority P2. `ui/src/components/workflow/WorkflowTextField.jsx:16` passes an insertion callback to the rewritten hook but supplies neither `isTargetCurrent` nor `onRecoveredTranscript`, and renders no `recoverableTranscripts`. The hook moves disabled/unmounted results to recovery at `ui/src/hooks/useVoiceRecording.js:71`. A successful transcript can therefore become invisible when the user switches stage or item. Re-enabling a field can also leave its old session token rejected by the field callback with no recovery.

Required outcome. Store recoverable text above the field with the original creator/item/field/session identity, display it explicitly, and allow deliberate copy or insertion. Late results must preserve intervening typing and never enter another account/item. Test disable, re-enable, stage change, item switch and unmount using deferred transcription.

### R3 — Production assets are older than the integrated source

Priority P2. `ui/dist/index.html:11` still references the earlier `index-CexggIEO.js` bundle built before Settings, Preferences, DiscoveryPane, HistoryPanel and later fixes were integrated. FastAPI serves the bundled assets, so a successful source test does not establish the production entry point.

Required outcome. Rebuild once after the source batch is stable, verify the manifest references the new emitted assets, and repeat the real browser journey against that build. Only the integrator writes `ui/dist/**`.

### R5 — Speech-recognition errors leave the recognition session active

Priority P1. In `ui/src/hooks/useVoiceRecording.js`, `recognition.onerror` calls `fail()`, which releases the MediaRecorder stream and updates state but never stops or aborts the SpeechRecognition object. `deliver()` also lacks a failed/ended-session guard. The new recovery regression at `useVoiceRecording.recovery.test.js:256` fails because recognition was never stopped. A later recognition result can still reach the insertion callback after an error.

Required outcome. Stop or abort recognition on errors, invalidate delivery for failed/ended sessions, and make cleanup idempotent. Test late events after failure, normal final delivery after a user stop, and unmount independently. Include this repair in W0-A.

### R4 — Rich editorial context has no durable operation contract yet

Design gate for C30. `schemas.py:163` stores an operation's snapshot as the original item `Context`. The new `context.py:99` snapshot also includes creator profile and approved preference revisions. No writing route consumes or durably records it yet.

Required outcome. Freeze a backward-compatible storage/serialization contract before generation. Persist the complete editorial snapshot with the operation before the provider call, retain original input-version identity, and replay the original request context after settings change. Keep legacy operation rows readable. This is pending integration, not an existing generation-route regression.

## Parallel execution rules

Run three production workers plus one integrator/reviewer, matching the four available slots. Worker edits proceed concurrently. Heavy frontend/backend checks queue through the existing named-mutex runner because concurrent runtimes have repeatedly timed out on this Windows host.

The integrator owns shared writes throughout all waves.

- `content_machine/workflow/routes.py`, `migrations.py`, `schemas.py` and `format_registry.py`.
- `content_machine/storage/db.py`, shared API bootstrap and deployment entry points.
- `ui/src/App.jsx`, `ui/src/app/tabs.js`, root orchestration and cross-feature hook interfaces.
- `ui/dist/**`, combined evidence and checkpoint status.
- Contract amendments and migration integration.

Every worker receives its exact owned paths, dependency contracts and acceptance tests. Tell each worker it shares the checkout and must preserve other edits. Workers report scope drift before editing a shared file. They do not commit, push, deploy, read credentials or contact live providers as part of offline implementation.

Prefer a short independently reviewable slice per worker. A slice has one outcome, one concrete test command and an explicit stopping boundary. Reuse the existing domain services. Keep source files near 300 lines and preserve exact approved bytes, owner identity, CAS, retry keys and immutable history.

## Wave 0 — Restore a trustworthy integration baseline

All three lanes start together. This is the immediate dispatch after the usage limit clears.

| Lane | Owned work | Deliverable and acceptance |
| --- | --- | --- |
| W0-A voice safety | `ui/src/hooks/useVoiceRecording*.js`, `WorkflowTextField.jsx` and its tests, a new recovery display module | Repair R2 and R5. Final text is either inserted into its still-valid target or recoverable with explicit ownership. Recognition errors release the session and reject late events. Permission denial leaves typing usable. |
| W0-B discovery transport | `safe_rss.py`, new `safe_rss_process.py`, and matching tests | Repair R1. Demonstrate child termination, bounded output/concurrency, verified TLS hostname with pinned public IPs, redirect checks and a credential-free child environment. All tests mock DNS and networking. Report packaging limits. |
| W0-C independent review | Read-only review of settings/preferences/context and current source diff | Verify owner isolation, real failed-commit rollback, preference conflict/cap behavior, legacy mapping and C29 snapshot semantics. Submit actionable findings with changed line locations. |

Integrator actions after lane results.

1. Review interrupted source first. Preserve existing RED/GREEN evidence and distinguish product failures from test-fixture mistakes.
2. Run focused and full backend discovery through the storage guard.
3. Run isolated frontend suites with `--pool=forks --maxWorkers=1 --no-file-parallelism`. Keep a generous timeout for known slow interaction checks and report any remaining timeouts.
4. Rebuild and repair R3. Browser-check actual build at desktop/mobile widths and the manual flow with temporary storage.
5. Freeze source hashes and accept only checkpoint requirements actually met. Update the queue so it no longer says C13 while later work is integrated.

Gate. Backend collection, current-tree unit suites and production build pass. Transcript recovery works. A transport prototype may remain disabled with an explicit unresolved security gate.

## Wave 1 — Freeze AI operations and prepare hosted foundations

| Lane | Owned work | Dependency and acceptance |
| --- | --- | --- |
| W1-A operation lifecycle | New `workflow/operations.py`, operation repository helpers and offline tests | Draft richer operation schema amendment for integrator. Begin operation atomically with frozen version and editorial snapshot. Complete/fail idempotently. No DB transaction remains open during a network call. Concurrent identical requests do not cause duplicate provider work. Retry/restart state is explicit. |
| W1-B platform adapters | New `workflow/writing_adapters.py`, per-format modules and tests | Consume the frozen editorial snapshot through a provider interface. Return proposed segments without editing the item. Grounding tests capture actual model inputs. Instagram captions and Reel scripts are distinct. Preserve X order, script visual markers and newsletter format. |
| W1-C hosted schema and auth contract | New reviewed `supabase/migrations/**`, hosted auth module/tests and setup packet | Specify Supabase Auth/Google/anonymous guest identity, RLS and durable Postgres ownership. Preserve SQLite callers. Offline tests reject forged, expired, wrong-issuer and wrong-audience identities. Real project configuration is a later gate. |

Integrator actions. Approve and migrate the richer operation storage contract. Freeze explicit provider signatures and failure envelopes so adapter and UI workers can start without changing each other's assumptions.

## Wave 2 — Connect generation, Council and author decisions

| Lane | Owned work | Dependency and acceptance |
| --- | --- | --- |
| W2-A generation HTTP | `workflow/writing.py`, `writing_routes.py`, focused tests | Uses W1 operation/adapter contracts. An explicit request creates a proposal associated with its original immutable input. Provider failures remain failures. No template fallback appears as a generated result. |
| W2-B Council review | `workflow/reviews.py`, focused tests, narrowly scoped Council seam | Single advice pass on exact frozen draft and creator context. Keep raw/normalized scales explicit. Sanitizer/writer changes are proposals. Retain rubric/obfuscation and existing CLI iteration behavior. |
| W2-C UI proposal/review | `ReviewPanel.jsx`, proposal comparison component, API-client extensions and tests | Build against frozen fixtures. Show actionable advice and exact current/proposed segments. Explicit acceptance becomes a new working revision and invalidates approval. Cancellation preserves text. Late responses cannot navigate or overwrite newer edits. |

Integrator actions. Wire shared hook and route changes. Set readiness true only for adapter/route pairs that pass the normal HTTP/UI path. Reconnect preferences disclosure after real snapshot consumption is verified.

Gate. A recorded provider fixture can complete Idea → draft proposal → optional review/skip → exact approval → exact export for every retained format. Live model validation stays separately recorded.

## Wave 3 — Honest guest and provider behavior

These lanes can start as soon as their interfaces from Wave 1 are frozen. They need not wait for every Wave 2 screen.

| Lane | Owned work | Deliverable and acceptance |
| --- | --- | --- |
| W3-A guest lifecycle | Guest bootstrap/transfer service and tests | Labelled per-guest editable examples, idempotent seed, durable return visits, explicit transfer after Google sign-in and proof of both identities. Never delete ambiguous legacy data. |
| W3-B truthfulness and legacy audit | C38–C43 backend route inventory and focused failure fixes | Audit Council, distribution, briefing, synthesis and wording fallback results. Preserve actual errors and identify provider/seed/fallback outcomes. Audit each retained legacy route for cross-owner reads/writes before exposing hosted private workspaces. |
| W3-C Cloudflare evaluation | Provider adapter, offline fixtures, setup instructions and evaluation harness | Implement selected Workers AI interface and routing. Confirm model availability/terms from current official sources. Evaluate non-sensitive engineering samples only after credentials are configured. Record cost/quota, latency, grounding and schema failures. |

Integrator actions. Install explicit guest/private entry, connect auth session lifecycle, maintain tab/draft identity on sign-in/out, and keep guest AI outcomes tied to real operation records.

## Wave 4 — Durable hosted implementation and migration rehearsal

| Lane | Owned work | Deliverable and acceptance |
| --- | --- | --- |
| W4-A Postgres transactions | Hosted repository modules and database tests | Port accepted owner/CAS/idempotency/version/approval semantics to Postgres. Retry and concurrent commit failures cannot acknowledge uncommitted data. |
| W4-B auth/session UI | Supabase browser session client, sign-in/guest entry and focused tests | Google plus guest, token expiry/refresh/sign-out, private work and transfer offer, no secret keys in browser bundles. |
| W4-C migration/recovery | C47–C48 audit, migration fixtures and restore rehearsal | Owner assignment is explicit. Preserve legacy comments/history, verify recoverable backups, restart durability and A/B isolation. |

Integrator gate. Real Supabase configuration, Google OAuth redirect setup, Vercel environment and durable database access must exist for live hosted checks. Credentials stay local. Offline implementation can proceed while those external prerequisites are pending.

## Wave 5 — Release acceptance

Three bounded review lanes run concurrently after feature integration.

1. Functional reviewer checks every destination/format, saved-work resume, failure/retry, review skip, approval revision, thread boundaries, copy/download and guest transfer.
2. Accessibility/visual reviewer checks keyboard-only journeys, labels/focus, screen reader status, 375/768/1280-pixel layouts, shared theme, icons and recovery states.
3. Security/storage reviewer checks forged auth, two-creator isolation, source redirects/DNS rebinding, legacy routes, concurrent operations and restart recovery.

Integrator runs the final suites and production build once all accepted source repairs are integrated. Verify deployed behavior only after authorized configuration/deployment steps. The release record must distinguish offline tests, real browser checks, live AI checks and hosted persistence checks.

## Review and repair loop for every lane

Use this dispatch skeleton.

> Work in the implementation checkout. Own only [paths]. Other workers share this checkout. Preserve their changes. Implement [one outcome] against [frozen contract]. Write failing regression tests where required by AGENTS.md, then minimal readable code. All Python tests use the guarded runner. Queue heavy checks through the serialized wrapper. Return changed files, exact commands/exit codes, evidence paths, unresolved issues and integration needs. Stop at this slice's acceptance boundary.

Use this repair skeleton.

> Review found [concrete failing behavior] at [file and line]. Reproduce [scenario], repair only your scope, preserve accepted behavior [invariants], and rerun [focused checks]. Keep the original failure evidence and report the new source hashes. Stop for review.

The integrator accepts a slice only after checking its actual source diff, one normal entry-point test and relevant failure/retry/ownership coverage. An interrupted message, self-reported success or passing mock-only test does not establish a live provider/deployment outcome.

## Verification commands

Use the configured Python executable and existing controller wrapper.

- Backend focused checks. `batch-test-runner.py --kind backend --worker <id> -- -m pytest <owned tests> -q`
- Backend required regression. `batch-test-runner.py --kind backend --worker integrator -- -m unittest discover -s tests`
- Frontend focused checks. `batch-test-runner.py --kind frontend --worker <id> -- <owned tests> --pool=forks --maxWorkers=1 --no-file-parallelism --testTimeout=60000`
- Production build. Pinned Node 22 executes `ui/node_modules/vite/bin/vite.js build` from `ui`, once source writes finish.
- Preserve each run's output under `.orchestration/controller/direct/` or the worker's evidence directory. Keep evidence outside product commits.

## Schedule and remaining count

Do not promise a completion time before the AI-operation and hosted-storage spikes pass. The speed improvement comes from overlapping independent lanes and centralizing shared integration. Account usage limits and credentials are external gates.

The current count is nine open checkpoints after the ten-checkpoint acceptance on November 7: C20, C38, C39, C44, C45, C46, C48, C49 and C50. Next are hosted private/guest integration and remaining recovery work. Browser and release gates stay open until actual verification is available. Reduce the count only when the evidence and exact reviewed tree justify it.





