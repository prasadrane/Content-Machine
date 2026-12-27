# Additional local recovery and resume tasks

Accepted November 7, 2026 against the existing uncommitted worker checkout. These complete three local subtasks; parent checkpoint status remains **42 accepted of 51**, with nine broader gates open.

## Completed

- [x] **S04 — Combined local recovery bundle (C48).** Added `workspace_recovery.py`, composing the existing SQLite and attachment utilities. Explicit quiescent confirmation is required. A database write reservation covers capture; attachment inventories are checked before/after. Both parts are verified and published together in one new directory. Restore also verifies both parts before publication, never overwrites live inputs or existing destinations, and preserves historical approvals, legacy comments, exact export bytes and attachments. Recovery data is labelled unapproved; no ownership migration or editorial approval is inferred.
- [x] **S05 — Self-contained WAL snapshots (C48).** Fixed standalone database backups to normalize only the new private snapshot to DELETE journal mode. Source WAL mode is preserved; no temporary WAL/SHM files are required by the published backup. A dedicated regression plus the combined recovery tests cover the previously failing behavior.
- [x] **S06 — Resume an acknowledged approval after remount (C20/C44).** The real `App` test now starts from a saved LinkedIn approval, unmounts/remounts, resumes the same acknowledged version and copies its exact text, including Unicode, whitespace and newlines. It verifies no creation, save, review-skip or approval mutation is replayed. This jsdom test uses mocked domain clients; it is separate from the earlier actual local HTTP journey and from rendered browser acceptance.

## Verification

| Check | Result | Controller evidence |
| --- | --- | --- |
| New recovery tests before implementation | Failed: missing module | `local-fruit-recovery-red.txt` |
| Initial composed recovery | Exposed private WAL sidecars; fixed at snapshot creation | `local-fruit-recovery-green.txt` is the later passing run |
| Focused combined/SQLite/attachment recovery | 33 passed, exit 0 | `local-fruit-recovery-final.txt` |
| Full backend pytest | 737 passed, exit 0 | `local-fruit-backend-pytest.txt` |
| Required guarded unittest discovery | 607 passed, exit 0 | `local-fruit-backend-unittest.txt` |
| Normal App manual journey/resume tests | 3 passed, exit 0 | `local-fruit-app-direct.txt` |
| Production build | Passed, exit 0; `index-BNgvHT40.js`, `index-BSGQF9u0.css` | `local-fruit-production-build.txt` |

Logs and SHA-256 source/test/bundle manifest are under `.orchestration/controller/direct/` (`local-fruit-source-hashes.json`). Backend tests ran through the serialized production-storage/credential guard with disposable data. The frontend wrapper's fork and thread attempts timed out before collecting tests; the same pinned Node runtime then ran the isolated test directly and passed all three tests. No test assertions were relaxed and no Vitest/project pooling configuration was changed. Only focused frontend checks were rerun because no frontend implementation changed. Diff whitespace checks passed.

Recovery tests include writer exclusion and lock release, both-part roundtrip, exact historical export and comments, existing destinations, overlapping inputs, source mutation, bundle mutation during restore, corrupt database/files, manifest tampering, interrupted second-leg capture/restore, and concurrent destination publication. Only disposable test paths were touched.

## Use and boundaries

Worker documentation: `docs/implementation/migration-recovery.md`. Call `backup_workspace(database_path, attachment_directory, new_backup_directory, quiescent=True)`, then `inspect_workspace_bundle` or `rehearse_workspace_restore` with explicit paths. No live backup or real-data migration was performed in this packet.

Stop app and attachment writers first. This is a quiescent local recovery rehearsal with a SQLite write reservation, not an online filesystem snapshot. The caller chooses which attachment tree is included; environment credentials and other directories are not discovered or copied. Trusted local filesystem assumptions, hard-termination staging and power-loss limits are documented. The restored directory is not activated automatically.

C48 remains open for explicit legacy ownership migration and hosted recovery. C20/C44/C49 still require actual rendered browser checks. C38/C39/C45/C46/C50 retain hosted/integration/release requirements. No deployment, commit, push, live provider call or production credential access occurred in this packet.
