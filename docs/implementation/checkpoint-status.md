# Checkpoint status

Updated November 7, 2026. A checked box means formal acceptance is recorded in the controller queue. An unchecked implemented task still needs criterion-by-criterion acceptance.

**42 accepted of 51. 9 await acceptance.**

Pending verification: [guest bridge and restored-workspace migration checks](guest-bridge-pending-verification.md) are written and source-reviewed with three subagents. Automatic approval-review usage failure prevented post-change tests; these changes are not accepted. Earlier green suites do not cover this latest packet.

Latest local subtasks [S04–S06 are complete](local-fruit-acceptance.md): combined quiescent workspace recovery, self-contained WAL backups and approved-work remount/resume coverage. Checks passed 737 pytest, 607 unittest and 3 App tests plus build. These do not replace the remaining hosted/migration/browser criteria.

Latest follow-up: [local workflow/routing/auth verification](local-routing-auth-verification.md) records a real HTTP approval/export journey, exact candidate Cloudflare routing, direct anonymous ES256 auth/logout, 39 focused tests, 594 backend unittest tests and build success. Three corrected live fixture formats passed; long-form timed out. Browser access is still disabled and broad live/hosted acceptance is open. No parent checkpoint was accepted from these subtask checks.

November 7 configuration subtasks are complete as recorded in [integration configuration](integration-configuration.md): Supabase/provider settings and Vercel public variables prepared, Cloudflare token verified active, and ignored local backend/frontend environments configured. Local startup/six HTTP readiness checks and one real source-grounded fixture inference also passed; see [verification](setup-readiness-verification.md). These checks do not accept any of the nine remaining parent checkpoints. Rendered browser workflow, actual hosted sign-in/storage and broader live editorial/quota acceptance remain unverified.

The main acceptance records are [C21 and C22](c21-c22-acceptance.md) and [C40 and C41](c40-c41-acceptance.md). Earlier C00 through C12 acceptance remains recorded in the controller evidence.

## Complete checklist

- [x] **C00** Prove the Freebuff transport and capture the baseline. Accepted.
- [x] **C01** Freeze implementation decisions and the logical contract. Accepted.
- [x] **C02** Define workflow domain schemas. Accepted.
- [x] **C03** Add additive workflow storage migration. Accepted.
- [x] **C04** Resolve trusted principals for workflow requests. Accepted.
- [x] **C05** Store and list owned working items. Accepted.
- [x] **C06** Persist immutable content snapshots. Accepted.
- [x] **C07** Approve and export an exact saved artifact. Accepted.
- [x] **C08** Restore versions and create linked adaptations. Accepted.
- [x] **C09** Expose owned item CRUD through a small API router. Accepted.
- [x] **C10** Expose history, approval and export actions. Accepted.
- [x] **C11** Create a platform registry and recognizable icons. Accepted.
- [x] **C12** Add workflow domain API clients. Accepted.
- [x] **C13** Manage acknowledged workflow state and saves. Accepted; see [five-task acceptance](five-task-acceptance.md).
- [x] **C14** Build the real saved-content landing. Accepted; see [Batch 2 acceptance](batch2-acceptance.md).
- [x] **C15** Capture own material in the Idea stage. Accepted; see [Batch 2 acceptance](batch2-acceptance.md).
- [x] **C16** Provide one manual draft editor and explicit AI skip. Accepted; see [Batch 2 acceptance](batch2-acceptance.md).
- [x] **C17** Present the actual approval decision. Accepted; see [Batch 2 acceptance](batch2-acceptance.md).
- [x] **C18** Copy and download the approved payload. Accepted; see [five-task acceptance](five-task-acceptance.md).
- [x] **C19** Replace tool navigation with the integrated Workflow. Accepted; see [Batch 2 acceptance](batch2-acceptance.md).
- [ ] **C20** Validate the complete internal manual slice. Actual local HTTP journey and App remount/approval/exact-copy checks pass; current-build rendered browser journey remains unverified. See [local completion](local-fruit-acceptance.md).
- [x] **C21** Persist real author facts and source configuration. Accepted.
- [x] **C22** Edit profile and sources through Settings. Accepted.
- [x] **C23** Scope governed writing preferences to their creator. Accepted; see [five-task acceptance](five-task-acceptance.md).
- [x] **C24** Simplify Lessons to the single preference editor. Accepted; see [Batch 2 acceptance](batch2-acceptance.md).
- [x] **C25** Attach real discovery sources to the working item. Accepted; see [ten-checkpoint acceptance](ten-checkpoint-acceptance.md).
- [x] **C26** Unify discovery presentation inside Idea. Accepted; see [Batch 2 acceptance](batch2-acceptance.md).
- [x] **C27** Make voice results target a stable field context. Accepted; see [Batch 3 acceptance](batch3-acceptance.md).
- [x] **C28** Place labeled dictation beside intake and editing. Accepted; see [Batch 3 acceptance](batch3-acceptance.md).
- [x] **C29** Build an owner-specific editorial context snapshot. Accepted; see [five-task acceptance](five-task-acceptance.md).
- [x] **C30** Generate the initial selected-platform draft. Accepted; see [ten-checkpoint acceptance](ten-checkpoint-acceptance.md).
- [x] **C31** Add the actual Instagram caption adapter. Accepted; see [ten-checkpoint acceptance](ten-checkpoint-acceptance.md).
- [x] **C32** Add the actual Instagram Reel-script adapter. Accepted; see [ten-checkpoint acceptance](ten-checkpoint-acceptance.md).
- [x] **C33** Preserve and validate X-thread segments. Accepted; see [ten-checkpoint acceptance](ten-checkpoint-acceptance.md).
- [x] **C34** Preserve short/long YouTube script capabilities. Accepted; see [ten-checkpoint acceptance](ten-checkpoint-acceptance.md).
- [x] **C35** Preserve newsletter and generic-script capabilities. Accepted; see [ten-checkpoint acceptance](ten-checkpoint-acceptance.md).
- [x] **C36** Associate AI review with its exact owned snapshot. Accepted; see [ten-checkpoint acceptance](ten-checkpoint-acceptance.md).
- [x] **C37** Connect drafting, AI feedback and revision comparison. Accepted; see [five-task acceptance](five-task-acceptance.md).
- [ ] **C38** Separate provable demo records from creator work. Owned saved-work provenance labels complete; hosted bootstrap/transfer and full migration lineage acceptance remain pending. See [local tasks](three-local-tasks.md).
- [ ] **C39** Remove automatic public-demo seeding from the real entry. Shared seeding removed and hosted default-SQLite fallback blocked. Deployment storage/restart acceptance remains pending.
- [x] **C40** Return actual Council and distribution failures. Accepted.
- [x] **C41** Return actual briefing and synthesis failures. Accepted.
- [x] **C42** Report wording-assistance fallback outcomes honestly. Accepted; see [ten-checkpoint acceptance](ten-checkpoint-acceptance.md).
- [x] **C43** Retire Audio/demo navigation and UI emoji throughout entry points. Accepted; see [Batch 2 acceptance](batch2-acceptance.md).
- [ ] **C44** Add safe item history and stable browser navigation. Implemented; owned snapshot, no-AI-replay and Back/Forward checks pass in jsdom. Actual browser acceptance remains pending: browser use is disabled in Work settings. See [Batch 3 evidence](batch3-acceptance.md).
- [ ] **C45** Validate the hosted authentication/storage adapter. Partial. Hosted auth/storage contract needs real database validation.
- [ ] **C46** Implement the selected hosted adapter in reviewed subpackets. Partial. Hosted Postgres integration and guest lifecycle remain pending.
- [x] **C47** Audit every legacy route and file for creator isolation. Accepted; see [ten-checkpoint acceptance](ten-checkpoint-acceptance.md).
- [ ] **C48** Rehearse migration and durable recovery. Separate and combined quiescent SQLite/attachment recovery, writer exclusion and self-contained WAL snapshots pass. Explicit legacy ownership migration and hosted recovery remain pending. See [local completion](local-fruit-acceptance.md).
- [ ] **C49** Complete keyboard, screen-reader and responsive journeys. Partial. Full keyboard, screen-reader and rendered responsive journeys remain pending.
- [ ] **C50** Run full release verification and final diff review. Offline suites and production build passed. Final release and live/hosted gates remain pending.

## Verification boundaries

The checklist covers the full 51-checkpoint plan. Current implementation is uncommitted in the isolated worker checkout. Provider fixture tests, actual database tests, rendered browser checks and live hosted checks retain separate evidence.

All recorded accepted checkpoints are checked above. Other implemented tasks retain an open acceptance status until every requirement is confirmed.





2026-11-08 browser verification: docs/implementation/workflow-ui-verification.md; C20,C44 accepted (44/51). C49 open (screen reader, phone keyboard).
2026-11-08: C38,C39,C45,C46,C48 accepted (49/51) - docs/implementation/hosted-checkpoints-acceptance.md. Open: C49, C50.
