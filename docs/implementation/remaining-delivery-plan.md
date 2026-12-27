# Remaining delivery plan

Updated November 7, 2026. This is the execution order for the remaining work; checkpoint requirements in `workflow-tasks.json` remain authoritative. Start state: 17 accepted, 34 awaiting acceptance. Current state: **42 accepted, 9 pending** after the [ten-checkpoint packet](ten-checkpoint-acceptance.md). C25, C30–C36, C42 and C47 are accepted. C44 implementation/jsdom checks pass, but actual browser acceptance is pending because browser use is disabled in Work settings. Next: hosted private/guest integration and remaining recovery work, then browser/release acceptance. Existing implementation is reused, not rewritten.

## Working rules

Current priority: verify the [written guest-bootstrap bridge and repeat-migration regression](guest-bridge-pending-verification.md). Post-change tests/build remain unrun due an automatic approval-review usage-limit failure. The prepared controller verification script uses the established guarded test wrapper. No packet acceptance from source review alone.

Latest: [S04–S06 are complete](local-fruit-acceptance.md): combined local recovery, standalone WAL snapshot fix and remount/approval/exact-copy coverage. The next recovery work is explicit legacy ownership migration and hosted recovery, not separate DB/attachment composition. Actual rendered browser gates remain open. Parent totals remain 42/51.

Latest local progress: [S01–S03 are complete](three-local-tasks.md), covering hosted fallback prevention, stored guest-example labels and attachment recovery. Parent checkpoint totals remain 42/51; the nine listed browser/hosted/recovery/release gates still need their full acceptance.

- Product checkout: `.orchestration/worker`; planning and acceptance records: main checkout. Preserve all existing changes. No Freebuff.
- Finish one bounded batch before expanding scope. Read only its requirements, changed implementation and relevant tests. Keep full test logs in controller evidence; return counts and failures only.
- Use agents only for independent deliverables with explicit file ownership and a short handoff. Shared hooks, app wiring, tracker updates and builds have one integrator. Do not launch overlapping reviews or full-history agents for small acceptance work.
- Write failing regression tests before repairs. Use the existing serialized guarded test wrapper and disposable storage. Never call live providers during offline checks.
- Run focused checks after each repair; one required backend unittest regression and one production build at each integrated batch boundary. Do not repeat unchanged successful checks.
- Acceptance requires every checkpoint criterion, normal entry-point coverage, relevant failure/ownership/race evidence, and reviewed source hashes. Existing green tests alone are not acceptance.
- Mark only verified checkpoints complete. Record offline, rendered browser, live provider and hosted database evidence separately. Keep externally blocked work open and continue independent local work.

## Ordered batches

| Batch | Checkpoints | Concrete work and completion gate |
| --- | --- | --- |
| 1: Finish current work | C13, C18, C23, C29, C37 | Verify pending runtime wording changes and new author-decision tests. Review save/retry races, exact approved export, preference ownership/governance, immutable context and explicit proposal acceptance. Repair only demonstrated gaps. Run focused frontend/backend checks, shared regression and build; record criterion mapping and hashes; update all trackers together. |
| 2: Manual creator journey | C14–C17, C19, C24, C26, C43 | Review existing saved-content landing, equal idea/draft entry, selected platform, draft/review skip, approval, integrated navigation, Lessons and discovery presentation. Verify normal App wiring and failure states. Remove only demonstrated UI noise or inconsistencies. Accept presentation separately from disabled live RSS. |
| 3: Voice and history | C27, C28, C44 | Verify stable dictation target, cancellation/late transcripts/recovery, labeled field controls and history restore. Finish URL identity, deep-link prerequisites and Back/Forward behavior. Browser-dependent criteria remain open until actually exercised. |
| 4: AI formats and truthful outcomes | C30–C36, C42 | Use a shared table of all eight supported destination/format pairs. Verify frozen owned input, structural validation, operation persistence, cancellation/retry, no automatic draft replacement and wording provenance/failure behavior. Reuse common fixtures; cover each format's actual constraints. Live Cloudflare evaluation is separate from offline adapter acceptance. |
| 5: Hosted private/guest workspaces | C38, C39, C45, C46 | Complete Postgres semantics and mounted trusted-auth wiring; resolve text/JSONB domain mismatch. Add guest bootstrap, truthful example labels, durable return visits and explicit lineage-preserving transfer. Require real Postgres transaction/concurrency/RLS tests and configured Supabase/Google/Vercel checks before hosted acceptance. |
| 6: Isolation, discovery and recovery | C25, C47, C48 | Finish independent RSS transport/security acceptance before enabling live fetching. Complete legacy route/file isolation inventory and attachment plus hosted backup/restore rehearsal. Check creator A/B separation, redirects/rebinding, restart durability and explicit ownership migration. |
| 7: Release journey | C20, C49, C50 | Exercise complete manual/AI/guest journeys against the current build; keyboard, screen reader, focus and responsive layouts. Review final exact tree, run final suites/build once fixes settle, and verify hosted deployment and live AI only with actual configuration. Record remaining limitations without checking off incomplete gates. |

These groups cover all 34 pending checkpoints exactly once. C25 backend security can proceed independently of C26 presentation; browser navigation can proceed independently of hosted credentials. The order is a default, not a reason to idle on external prerequisites.

## Efficient parallel lanes for larger batches

At most two implementation lanes plus the integrator when parallel work saves time. No new agents are needed for Batch 1's already-written fixes.

- Batch 2: one lane for saved-content/Idea/approval; one for Lessons/discovery presentation. Integrator owns shared workflow state and navigation.
- Batches 3–4: voice/history and format adapter verification can overlap after Batch 2 contracts settle. Freeze shared API fixtures first.
- Batches 5–6: hosted database/auth, guest lifecycle and RSS security are independent ownership areas. Integrate auth/guest boundaries centrally; serialize heavy tests.
- Batch 7: bounded functional, accessibility and security reviews may run independently on a frozen tree. Integrate repairs before one final regression.

## External prerequisites

Latest follow-up: [local routing/auth verification](local-routing-auth-verification.md) completes the local HTTP manual API journey, exact candidate route and direct anonymous Supabase verification/logout. Three live format fixtures passed; long-form timed out and broader provider acceptance is open. Browser control remains disabled; durable hosted integration still needs its database connection mode/credentials and real database acceptance. Parent totals are unchanged.

November 7 readiness update: Supabase provider/URL settings and Vercel public values are prepared; ignored local env files are populated; Cloudflare token verification succeeded. Local startup/six HTTP checks and one bounded real Qwen3.8-27B adapter extraction passed; model identity, fixture grounding/schema, latency and usage are recorded in [verification](setup-readiness-verification.md). See checked setup subtasks in [integration configuration](integration-configuration.md). Database credentials/integration, rendered browser/manual smoke, actual OAuth, broader editorial evaluation and quota/budgets remain open. No parent acceptance count changes.

Use `integration-configuration.md` for setup; keep credentials out of chat and evidence logs. Real hosted acceptance needs Supabase/Postgres and Google OAuth configuration. Cloudflare evaluation needs local credentials and current model/quota verification. Rendered/mobile and screen-reader checks need an available browser/accessibility surface. Do not count these as completed from mocks.

## Batch handoff

After each batch, record: accepted IDs; exact evidence and source hashes; demonstrated gaps still open; next batch and owned paths; required external action. Update `checkpoint-status.md`, `current-resume.md`, `parallel-delivery-plan.md` and controller queue consistently. Keep original task definitions intact.
