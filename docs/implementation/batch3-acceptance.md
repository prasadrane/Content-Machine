# Batch 3: dictation and safe navigation

Accepted C27 and C28 on November 7, 2026 in `.orchestration/worker`, branch `codex/workflow-implementation`, base `362814e1e0220cad84795be519bde264ead8262e`. Product changes remain uncommitted. C44 remains open for real-browser acceptance. Totals: **32 accepted, 19 pending**.

## C27 — Stable dictation targets

- Existing hook/recovery tests cover item, owner, field session, revision and intervening input checks; late transcripts recover under their original identity rather than entering another field/account.
- Browser recognition now reports processing after Stop until its final result/end or error, matching the existing audio-upload fallback behavior.
- Explicit cancellation releases the recording, clears processing and ignores late results. Existing tests cover disabled/unmounted fields, late microphone permission results, errors and failed recorder setup.
- `Dictation.integration.test.jsx` uses the real field and hook to verify keyboard Start/Stop/Cancel, unchanged typed input after cancellation and continued typing after permission denial.
- `WorkflowTextField.test.jsx`, `VoiceRecovery.test.jsx` and both voice-hook suites cover target safety and recovery. Hardware microphone/provider transcription is not claimed by these simulated-browser tests.

## C28 — Dictation at the actual fields

- Labeled Dictate/Stop controls remain beside notes, experience, interpretation and draft fields; no Audio destination is required.
- Field status distinguishes requesting permission, listening, processing and errors. Cancel is keyboard accessible; it does not clear existing input.
- Recovered transcripts are editable before explicit copy. Copy denial retains selectable text, and original item/field/revision remains visible. No automatic cross-item insertion is added.
- Optional contextual help explains the actual browser-recognition versus server-upload path and continued typing. It makes no claim that browser-provider recognition runs entirely locally.
- Source changes are in `WorkflowTextField.jsx`, `VoiceRecovery.jsx` and `useVoiceRecording.js`; normal field and hook tests cover them together.

## C44 — Implemented, real-browser gate still open

- Native hash URLs identify Workflow items/stages plus Lessons/Settings. They contain opaque IDs and stage names, not creator content or credentials. Existing server-side ownership checks remain authoritative.
- `AppNavigation.integration.test.jsx` exercises direct Export without approval, Back/Forward preserving unsaved content, unfinished new-form input, Settings return, and rejecting item-changing navigation while dirty. Ready AI controls are present in a test that asserts no generation/review mutation is replayed.
- `HistoryPanel.test.jsx` loads exact owned snapshots read-only, compares them against the current draft and keeps previous comparison/current input when another load fails. Restore remains an explicit separate action and creates an unapproved revision. Focus returns to History on close and the workflow heading after a successful restore.
- Added `GET /api/workflow/items/{item_id}/versions/{version_id}` through the existing principal/connection dependencies and owner/item-bound version lookup. Normal-app snapshot tests cover exact bytes, cross-owner/cross-item denial, unchanged row counts and inability to grant approval by viewing an unapproved snapshot.
- Local browser discovery returned **“Local browser use is disabled in Work settings.”** No browser bypass was attempted. Actual Back/Forward and deep-link behavior in the built app remains unverified; C44 stays unchecked. Evidence: `batch3-browser-status.json`.

## Verification record

- TDD evidence: `batch3-backend-red.txt`, `batch3-voice-red.txt`, `batch3-navigation-red.txt`; the new-form edge failure and repair are recorded in `batch3-edge-tests.txt` and the subsequent focused run.
- Focused frontend: **57 passed** across 11 files; `batch3-frontend-focused.txt`.
- Focused backend history/export/snapshot checks: **15 passed**; `batch3-backend-focused.txt`. The final regression also covers the additional unapproved-snapshot test.
- Full backend regression: **551 passed**, exit 0; `batch3-backend-regression.txt`.
- Full frontend regression: **330 passed** across 68 files, exit 0; `batch3-frontend-regression.txt`.
- Production build: passed, exit 0; bundles `index-B5lKT8SP.js` and `index-BSGQF9u0.css`; `batch3-production-build.txt`.
- Source/test/bundle hashes: recorded in `batch3-source-hashes.json` after build.
- Both checkouts passed `git diff --check` before final documentation updates. App and all touched feature modules remain under their documented size limits.

Evidence is under `.orchestration/controller/direct/`. Python checks use the serialized production-storage guard and disposable storage. Frontend tests use isolated jsdom workers with simulated speech APIs. Live microphone, screen-reader/mobile, hosted durability and live AI remain separate gates. No deployment, commit or push is claimed.
