# Remaining implementation before the final browser pass

November 7, 2026. User instruction: defer all browser verification and perform it together at the end. This changes execution order, not acceptance criteria. C20/C44/C49 browser evidence and C50 final release remain open until that pass.

## Current non-browser packet

| Work | Current state | Required next evidence |
| --- | --- | --- |
| Guest bootstrap/session bridge | Written and source-reviewed; normal owned route/client plus strict anonymous proofs | Guarded backend/API/session tests, required regression and build |
| Private cold start and restart | New normal-app regression authored | Execute against current tree |
| Restored workspace/repeat migration | Regression authored; earlier combined recovery accepted separately | Execute new migration/seed-refresh case |
| Hosted config readiness | Parser and eight fixture tests authored; no connections or mounts | Execute fixture tests; configure real DB connection separately |
| Explicit legacy import | Bounded implementation packet in progress | Replay/edit preservation, provenance, owner mapping, quarantine, rollback tests |
| Guest transfer | Concrete proposed contract; no transfer implementation | Resolve archive/reference contract, then schema and atomic service tests; do not rewrite historical approvals |
| Postgres integration | Item/version repository exists unmounted; remaining services are SQLite-specific | Reconcile schema/input domain, implement reviewed repository boundaries and actual transaction/RLS/concurrency/restart checks |
| Cloudflare production use | Exact route installed; three corrected fixtures passed and long-form timed out | Remaining formats/Council, latency/reasoning decision, actual operation metadata and durable guest budget |

## External prerequisites and execution limitation

Owner reported password saved. A status-only file check confirmed all five: project origin present, direct mode selected, database URI present, expected host/port/database, and `sslmode=verify-full`. No credential values were displayed. This is not connection validation. Prepared `.orchestration/controller/verify-postgres-connection.py` performs an explicit read-only TLS connection probe and writes redacted status only; it does not install a driver or apply migrations. It remains unexecuted under the approval-review block.

The owner supplied the direct connection details: `db.<ref>.supabase.co`, port 5432, database/user `postgres`. Password is not yet supplied. User-run `.orchestration/controller/set-local-database-password.ps1` asks only for that password through a masked prompt, URI-encodes it, and saves server-only `SUPABASE_URL`, `CONTENT_MACHINE_DATABASE_MODE=direct` and `CONTENT_MACHINE_DATABASE_URL` in the ignored worker backend env. It does not enable hosted mode, connect or migrate. The generic `setup-postgres-environment.ps1` remains available for a different connection mode later. If the selected TLS chain needs a CA file, provision it separately and use a reviewed `sslrootcert` option. Saving a URI does not establish DNS/TLS/authentication/migration readiness and does not enable storage.

Automatic approval review failed due its usage limit when post-implementation checks were requested. Do not bypass it through another execution tool. Read-only inspection and source edits continued; no current runtime success is claimed. The owner can run the prepared guarded `.orchestration/controller/verify-guest-bridge.ps1` manually or the agent can run it after the review service is available. This script stops on failures. Earlier accepted test counts do not cover these new changes.

## Integration sequence

1. Verify/repair the current non-browser packet before expanding shared hosted wiring.
2. Complete Postgres schema and storage interface reconciliation on disposable PostgreSQL; settle unsupported text handling without silently changing content. Keep local SQLite semantics intact.
3. Integrate one service at a time: items/versions, approvals/export, operations/review, settings/preferences, guest bootstrap/transfer. Never inject a raw Postgres connection into SQLite SQL callers. Require committed acknowledgements and owner predicates throughout.
4. Verify hosted identity and data isolation with A/B/guest identities, retry/concurrency, failures and deployment restart. Apply only reviewed migrations after backup/recovery rehearsal.
5. Finish provider/guest-budget checks; keep manual workflow usable on provider failure.
6. Freeze the exact tree, run full non-browser suites/build, then perform the single consolidated rendered browser/navigation/accessibility/responsive pass requested by the owner. Repair findings and run affected checks before release disposition.

Parent acceptance remains 42/51 until each complete criterion is verified. No deployment or production migration was performed by this packet.
