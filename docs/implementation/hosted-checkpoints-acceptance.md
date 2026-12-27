# Hosted checkpoints C38, C39, C45, C46, C48 (2026-11-08)

Evidence: live opt-in suites against Supabase Postgres (direct, TLS verify-full with Supabase CA) in random `cm_verify_<hex>` schemas; production `public` schema untouched (still empty, no DDL applied).
Run: `CONTENT_MACHINE_LIVE_POSTGRES=1 python -m pytest tests/live_postgres_*.py` from `.orchestration/worker` (the guarded runner blocks the DSN, so live suites run directly).

- workflow: 10 pass (CRUD, idempotent replay, revision conflicts, ownership isolation, reopen durability, settings, frozen operations, deferred-commit rollback).
- http: 15 pass (mounted router, real ES256 JWT verification, forged/unauthenticated rejected before storage, guest transfer, approvals, exact downloads).
- budget: 15 pass (shared durable quota under concurrency).
- recovery: 11 pass (exact backup, atomic restore, injected-failure rollback, owned reopen).
- Fixed test isolation: deferred-commit test left `verification_*` objects in the shared schema, breaking the recovery inventory comparison in combined runs.
- Offline: backend 838 passed (guarded runner), frontend 354 passed.

Acceptance: C38 (provenance, labelled guest examples, unknown stays unknown, import twice), C39 (empty cold start, restart cannot replace settings, temp storage guarded), C45 (decision + prerequisites, /tmp rejected), C46 (adapter mounted, forged principals fail, data survives fresh sessions), C48 (partial failure preserves data, repeat migration/seed refresh safe).

Limits: restart boundary proven by fresh Postgres sessions, not a deployed Vercel restart. Production schema not applied; Supabase Auth identity restore and provider disaster recovery not rehearsed. These belong to C50.
