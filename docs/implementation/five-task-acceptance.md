# C13, C18, C23, C29 and C37 acceptance

Accepted November 7, 2026 against the uncommitted `.orchestration/worker` implementation checkout, branch `codex/workflow-implementation`, base `362814e1e0220cad84795be519bde264ead8262e`. All five checkpoints passed the shared regression and production build recorded below. Totals: 22 accepted, 29 pending.

## Requirements and evidence

| Checkpoint | Requirement | Verified source and focused evidence |
| --- | --- | --- |
| C13 | Delayed saves/loads cannot replace another item or newer text | `useWorkflow.js` serializes mutations/navigation and guards results by mounted generation and item. `useWorkflow.save.test.jsx` checks newer edits and blocking B navigation until A's save settles; `useWorkflow.load.test.jsx` checks stale list loads and unmount. |
| C13 | Stable retry keys; truthful acknowledgement before approval/export | Save tests compare the exact retry body/key and preserve failed/conflicted input. `useWorkflow.races.test.jsx` checks edits during skip, digest calculation and approval. `ExportStage.test.jsx` blocks dirty/unapproved output. Saving is explicit; the UI does not promise automatic saves. |
| C18 | Exact approved text, thread controls, appropriate download and linked adaptation | `ExportStage.jsx` renders the approved version/digest, exact segments, per-post copy, server binary download and explicit linked adaptation. Export API tests verify exact UTF-8 bytes, digest, content disposition and segment payload. |
| C18 | No model calls; no false Copied/download/publication claims | Normal-app `test_workflow_batch_acceptance.py` patches both router factories and confirms neither is constructed for export. `ExportStage.test.jsx` checks clipboard denial, digest mismatch, download initiation failure and object-URL cleanup. Successful feedback is only “Download started.” |
| C23 | Creator isolation, governed conflict/cap/consent, history and explicit legacy mapping | Mounted normal-app `test_workflow_preferences.py` covers cross-owner access, failed governance, pending AI proposals, concurrent cap, CAS, stable retries, write rollback and recoverable explicit legacy mapping. |
| C23 | Stop persists without rewriting approved artifacts | `test_workflow_batch_acceptance.py` stops a preference through HTTP, checks it disappears from later operation context and verifies the original approved version remains exact. |
| C29 | Owned immutable context and source-only writing | `test_workflow_context.py` checks A/B isolation, owned versions, immutable snapshots, later settings changes, no global knowledge fallback, title-only evidence without invented experience, transaction ownership and credential-bearing URL rejection. |
| C29 | Later settings affect new requests, not historical approved work | Normal-app batch test changes profile and stops a preference between configured runtime reviews. Earlier stored operation snapshots and approved version remain unchanged; the later request uses updated settings. |
| C37 | Draft suggestion, Council advice and one wording proposal are actual wired operations | `runtime.py` calls `suggest_wording` after Council review. `writing_adapters.py` validates the exact original segment and resulting format constraints, excludes internal IDs and returns no unchanged proposal. The normal HTTP test exercises this configured runtime with a mocked model router. |
| C37 | Explicit author decision; failure/late results preserve text | `useWorkflowAI.test.jsx` checks cancellation without save, explicit skip after review failure, accepted wording as a new unapproved revision, stable retries and stale/cross-item/unmounted responses. The batch HTTP test verifies a separate explicit save invalidates current approval while preserving its historical version. |
| C37 | Honest partial wording failure and readable comparison | Adapter tests retain Council advice when wording fails and suppress private provider diagnostics. `AIWorkflowPanel.test.jsx` verifies visible notes, current/proposed comparison and explicit segment acceptance. |

## Changes in this batch

Added the missing configured-runtime wording-proposal call and structural validation. Wording failure preserves valid Council advice and adds a sanitized visible note. Added normal HTTP context/export/acceptance tests, author-decision tests, blocked-navigation coverage and unchanged-wording validation. A test fixture was corrected to expect the existing retained judge label, `[a] Clarify`.

## Verification record

- Focused backend: **49 passed**, exit 0. `.orchestration/controller/direct/five-task-backend-focused.txt`.
- Focused frontend: **52 passed** across seven files, exit 0. `.orchestration/controller/direct/five-task-frontend-focused.txt`.
- Shared required backend unittest regression: **549 passed**, exit 0. `.orchestration/controller/direct/five-task-backend-regression.txt`.
- Production build: passed, exit 0; bundles `index-BsRVUoEG.js` and `index-BXIPPqk-.css`. `.orchestration/controller/direct/five-task-production-build.txt`.
- Source/test/bundle SHA-256 record: `.orchestration/controller/direct/five-task-source-hashes.json`, refreshed after build.
- Both working trees passed `git diff --check` before the final documentation updates.

All Python checks use the existing serialized production-storage guard and disposable storage. Frontend checks use jsdom and mocked APIs. These checkpoints do not establish live model quality, actual clipboard/browser download behavior, hosted Supabase persistence, screen-reader or rendered/mobile acceptance; those retain separate gates in the remaining plan.
