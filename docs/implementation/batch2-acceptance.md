# Batch 2: manual creator journey acceptance

Accepted November 7, 2026: C14, C15, C16, C17, C19, C24, C26 and C43. Product checkout: `.orchestration/worker`, branch `codex/workflow-implementation`, base `362814e1e0220cad84795be519bde264ead8262e`. Changes remain uncommitted. Totals: **30 accepted, 21 pending**.

## Requirement mapping

| Checkpoint | Evidence |
| --- | --- |
| C14: real saved-content landing | `ContentList.test.jsx` covers loading, actual empty, failed initial load, saved records, search/no matches/clear, stale refresh indication, and same-title references with independently addressed Resume actions. `useWorkflow.load.test.jsx` retains earlier records on refresh failure. Backend item tests use real disposable storage, independent same-title IDs and creator isolation. The landing reads workflow items, not discovery results. |
| C15: own material and selected destination | `AppWorkflow.acceptance.test.jsx` selects Instagram/caption, creates through the real App, captures notes, pastes exact whitespace, switches Idea/Draft and preserves both destination and input without profile, preferences or discovery calls. `IdeaStage.test.jsx` covers deliberate source attachment/removal without altering notes. `DiscoveryPane.test.jsx` covers truthful unavailable/loading/partial states. Optional experience/interpretation use the shared context record. |
| C16: one editor, explicit AI skip | The real-App and WorkflowTab journeys save the exact pasted artifact, record an explicit skip and reach approval without a score or interview. `DraftContext.test.jsx` edits the same optional Idea context from the draft without changing pasted text. Existing AI tests distinguish failed requests from skip and prevent stale proposals replacing edits. Backend item/version tests verify approval invalidation on content changes. |
| C17: actual approval decision | Real-App/WorkflowTab tests display the complete exact artifact, destination/format and skipped review state; explicit consent is required before Approve this version. `useWorkflow.races.test.jsx` covers failed approval, stable retry identity, pending edits, digest-time edits and rejection of receipts with a different item, digest, revision or approval ID. Receipt validation runs before acknowledging state or loading export. |
| C19: integrated Workflow | `AppWorkflow.acceptance.test.jsx` exercises creation, Idea, draft, explicit skip, human approval and exact copy through the actual App and real Workflow components. Resume opens the saved stage directly. Settings navigation retains the same unsaved idea/draft. `App.test.jsx`, `tabs.test.js` and Settings integration verify Workflow/Lessons/Settings registration and preserved mounted state. App stays within its documented size target. |
| C24: one governed preference editor | `PreferencesPage.test.jsx` covers empty/loading/load failure, active and pending entries, exact input on failure, blocked activation, explicit edited activation, stop, history and stable retries. No suggestion activates on load. Guidance distinguishes reusable preferences from item-specific factual corrections. The real-App manual journey finishes without visiting Lessons. Backend preferences/support tests exercise mounted owner-scoped governance, not just UI mocks. |
| C26: discovery inside Idea | `DiscoveryPane.test.jsx` covers one list, search/clear, deliberate Use this idea, partial failures and retained earlier results. Idea tests preserve notes on attachment/removal. The real-App acceptance test opens Manage sources from an existing unsaved idea, adds a source and returns to the same item, discovery choice and exact notes. Live RSS remains disabled under the separate C25 security gate. |
| C43: entry-point retirement and icons | Navigation remains only Workflow/Lessons/Settings; four stages live inside Workflow. The unused DemoBanner and its guide/sample-launcher tests are removed after confirming no application import. Real-App negative checks exclude old tool/guide buttons. Source scan found no decorative emoji in mounted workflow/settings/preferences components. Actual fields retain labeled Mic controls through WorkflowTextField; AuthGate tests retain explicit Google/guest entry. This accepts navigation retirement, not unfinished hosted guest persistence. |

## Repairs

- Saved work gains search, clear/no-match feedback, truthful stale indication and collision-aware references for duplicate titles.
- IdeaContextFields is shared between Idea and the draft's expandable context panel; edits use the same controlled state.
- Approval responses must match the exact owner, item, acknowledged revision, destination, format, content, approval ID and requested digest before Export is enabled.
- Lessons explains that active preferences apply to future AI requests and factual corrections belong to individual content.
- The unused private-workflow demo guide component is deleted. Separate guest access is preserved.

## Verification

- TDD failure evidence: `batch2-red.txt` (five expected UI failures) and `batch2-approval-red.txt` (four mismatched receipts incorrectly advanced).
- Focused frontend: **66 passed** across 14 files, exit 0; `batch2-frontend-focused.txt`.
- Required backend unittest regression: **549 passed**, exit 0; `batch2-backend-regression.txt`.
- Full frontend regression: **320 passed** across 66 files, exit 0; `batch2-frontend-regression.txt`.
- Production build: passed, exit 0; `index-CAhk_Dm3.js` and `index-BSGQF9u0.css`; `batch2-production-build.txt`.
- Exact source/test/bundle hashes: `batch2-source-hashes.json`, 158 entries recorded after build. Removed guide paths are recorded in this document and the working-tree diff.
- Both checkouts passed `git diff --check` before final documentation updates.

Evidence files are under `.orchestration/controller/direct/`. Python checks used the serialized production-storage guard; frontend checks used isolated jsdom workers and mocked network boundaries. Real browser/clipboard/mobile/screen-reader validation remains open under C20/C49. Live provider, RSS security and hosted durability/transfer checks remain separate. No deployment, commit or push is claimed.
