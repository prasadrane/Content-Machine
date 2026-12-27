# Local startup and Cloudflare inference verification

Verified November 7, 2026. These are setup subtasks, not parent checkpoint acceptance. No product implementation, provider routing, deployment or acceptance count was changed.

## Completed

- [x] Start the implementation backend and Vite on temporary loopback ports using the prepared local configuration.
- [x] Verify backend `/api/health`, frontend HTML, transformed `src/main.jsx`, frontend-to-backend health proxy, owned-item listing and capabilities over actual HTTP.
- [x] Stop both temporary processes after verification.
- [x] Run exactly one bounded real Cloudflare request through the existing `CloudflareWorkersAI` adapter, with no retry or provider fallback.
- [x] Validate returned JSON through a strict Pydantic schema and verify its facts against the supplied synthetic source.
- [x] Record model identity, latency and returned usage without credentials.

## Local HTTP evidence

Six readiness checks passed using trusted-local identity and the separate configured local development home. AI and RSS remained disabled. No drafts were created or edited by this check. The initial attempt passed health/proxy/HTML but timed out during Vite's first module transformation with a three-second request timeout. The second attempt used a 40-second module-transformation timeout and passed all checks.

Evidence: `.orchestration/controller/direct/setup-local-readiness.json` and `setup-local-readiness-first-attempt.json`. Harness: `.orchestration/controller/setup-readiness-check.py local`.

## Cloudflare evidence

| Field | Observed result |
| --- | --- |
| Requested and reported model | `@cf/qwen/qwen3.8-27b` |
| HTTP status | 200 |
| Request count | 1 |
| Finish reason | `stop` |
| Latency | 3.235 seconds |
| Input / output tokens | 201 / 117 |
| Total tokens | 318 |
| Provider-reported neurons | 42.25908660888672 |
| Strict schema validation | Passed |
| Synthetic source grounding | Passed for the two requested facts |

Source: “During a local setup check, the API returned status ok. No performance measurement was recorded.”

Validated result: `{"status":"ok","performance_measurement":"not_recorded"}`.

Evidence: `.orchestration/controller/direct/setup-cloudflare-inference.json`. Harness: `.orchestration/controller/setup-readiness-check.py cloudflare`. This explicitly live harness reads the ignored local environment and must not run as an offline test.

## Remaining gates

Subsequent work is recorded in [local workflow/routing/auth verification](local-routing-auth-verification.md): real HTTP editing/approval/export and direct anonymous token verification passed; the exact candidate route is configured. Three live drafting formats passed and long-form timed out. The original extraction-only record above is preserved separately.

- [ ] Actual rendered browser/manual editing, approval and exact-export journey.
- [ ] Broader source-grounded editorial evaluation across the required formats and Council roles; reliability and latency distributions.
- [x] Install and test exact candidate Cloudflare route; see follow-up evidence. Existing relay defaults and local AI-off remain.
- [ ] Final default model assignments and actual per-operation provider metadata.
- [ ] Remaining daily neuron balance, rate-limit behavior and guest budget enforcement.
- [ ] Actual Google/anonymous sign-in, durable Postgres integration, owner isolation, transfer and restart/recovery acceptance.

Parent status remains **42 of 51 accepted**. C20/C38/C39/C44/C45/C46/C48/C49/C50 remain open. No offline regression was repeated because this packet changed only setup verification scripts and documentation, not product code.
