# C21 and C22 acceptance

Accepted November 6, 2026 against the uncommitted implementation worktree at `C:/Users/mamat/Github/Content-Machine/.orchestration/worker`, branch `codex/workflow-implementation`, base `362814e1e0220cad84795be519bde264ead8262e`.

The acceptance work added tests. Application implementation remained unchanged.

## C21 — Persist real author facts and source configuration

| Requirement | Verified evidence |
| --- | --- |
| Blank accounts contain no invented identity or employment history | Settings API tests assert an empty name, role and biography, revision zero and no sources. Switching creators returns separate records. Forged ownership input is rejected. |
| Updating one source preserves other sources | API tests create two feeds, edit or disable one and compare the untouched second record. Cross-owner update attempts are denied. Editing or disabling a configured source preserves exact evidence already attached to a working item and an immutable version. |
| Saved records survive reload and seed refresh | Normal-app HTTP requests reopen the same disposable database. An idempotent schema migration and actual runtime knowledge seed refresh leave saved profile and sources unchanged. |
| Save failures never acknowledge uncommitted data | Existing create/profile tests and the new source-update test force deferred foreign-key commit failures. Source and idempotency changes roll back. Retrying the same key succeeds and then replays without duplicate changes. |

Primary coverage is in `tests/test_workflow_settings.py` and `tests/test_workflow_support_integration.py`. The support tests use the normal FastAPI application and mounted settings routes.

## C22 — Edit profile and sources through Settings

| Requirement | Verified evidence |
| --- | --- |
| Profile completion is optional | Settings starts with optional blank factual fields. The real App integration opens and edits an active workflow draft with a blank profile. |
| A failed save preserves exact input | Profile and source failures preserve exact typed input and reuse the same request key on retry. Pending saves preserve newer edits. Dirty or pending state prevents destructive refresh. |
| Returning to Workflow restores the active item | The real App, WorkflowTab and SettingsPage integration retains the same open item and exact unsaved draft across navigation. Unsaved profile and source edits remain when returning to Settings. |
| Preferences have a single destination | The Settings link opens Lessons and its governed writing preferences view. |

Primary coverage is in `ui/src/components/profile/SettingsPage.test.jsx` and `ui/src/SettingsWorkflow.integration.test.jsx`. Supporting checks cover the Settings API client and application shell.

## Verification record

- Combined backend acceptance checks passed 13 tests, exit 0. Output is `.orchestration/controller/direct/c21-c22-backend-acceptance.txt`.
- Combined frontend acceptance checks passed 14 tests across four files, exit 0. Output is `.orchestration/controller/direct/c21-c22-frontend-acceptance.txt`.
- Required full backend unittest regression passed 543 tests, exit 0. Output is `.orchestration/controller/direct/c21-c22-unittest-regression.txt`.
- Exact source/test SHA-256 hashes are in `.orchestration/controller/direct/c21-c22-source-hashes.json`. `git diff --check` passed.

Python checks used the serialized production-storage guard and disposable SQLite storage. Frontend API calls were mocked in jsdom. Hosted Supabase persistence and rendered-browser validation retain their separate gates.

These acceptances bring the current total to 17 accepted checkpoints and 34 awaiting acceptance. The complete checklist is in [checkpoint status](checkpoint-status.md).
