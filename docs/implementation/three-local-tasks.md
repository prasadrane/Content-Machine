# Three unblocked local tasks

November 7, 2026. These are bounded implementation subtasks of remaining checkpoints, not a claim that three hosted/release checkpoints passed. Start: 42 accepted of 51; nine parent checkpoints remain open.

- [x] **S01 — Prevent hosted SQLite fallback (C39/C45).** Authenticated hosted requests without an explicit trusted storage factory fail before opening default local SQLite. Supported local callers and explicitly injected adapters remain compatible. This does not certify an injected adapter's durability.
- [x] **S02 — Show proven guest-example provenance (C38).** Normal saved-work summaries and UI label only examples recorded under the requesting owner. Titles do not infer demo status. Guest edits retain their origin; private work is not seeded or mislabeled. Hosted guest bootstrap/transfer is separate.
- [x] **S03 — Rehearse attachment recovery (C48).** Explicit directory backup and restore verify paths and byte hashes, reject unsafe links/traversal, publish only verified complete output and never overwrite an existing destination. This complements SQLite recovery; it does not establish a transactional database-plus-files snapshot or hosted recovery.

Product writes remain in `.orchestration/worker`. Integrator owns storage guard and final integration; separate workers own guest labels and attachment recovery. All preserve existing staged/unstaged/untracked changes. Focused tests precede one shared regression/build; Python tests use the guarded serialized runner and disposable storage. No real workspace data, deployment, commit or publication is part of this batch.

## Verification

- Storage focused checks: **28 passed**, `three-storage-focused.txt`; the new hosted case failed before the guard was implemented.
- Guest provenance focused backend: **29 passed**; UI: **6 passed**. `three-guest-labels-backend-green.txt` and `three-guest-labels-frontend-green.txt`. Ordinary-item payloads stay compatible by omitting absent provenance.
- Attachment recovery: **14 passed**, `three-attachments-focused.txt`; includes native symlinks, corruption, traversal/Windows aliases, interruption cleanup, empty directories, source changes and publication races.
- Shared full backend pytest: **723 passed**, exit 0; `three-backend-pytest.txt`.
- Required full backend unittest discovery: **593 passed**, exit 0; `three-backend-unittest.txt`.
- Affected UI plus actual App manual workflow: **12 passed** across three files, exit 0; `three-frontend-focused.txt`. The unchanged broader frontend suite was not repeated.
- Production build: passed, exit 0; `index-D4Qg7Aye.js`, `index-BSGQF9u0.css`; `three-production-build.txt`.
- Source/test/bundle SHA-256 manifest: `three-source-hashes.json`. Logs and hashes are under `.orchestration/controller/direct/`. Both checkouts passed `git diff --check`.

Accepted November 7 against the uncommitted worker tree. All Python runs used isolated storage and the production-data guard. Attachment recovery requires a quiescent trusted local filesystem; hashes detect corruption, not coordinated malicious replacement of manifest and payload. Windows publication is exclusive/atomic; other platforms require native `renameat2`. Hard process termination can leave private staging, never a published partial destination. Hosted auth, transfer, durable Postgres, coordinated workspace recovery and browser/release gates remain open. Overall checkpoint totals remain **42 accepted, 9 pending**.
