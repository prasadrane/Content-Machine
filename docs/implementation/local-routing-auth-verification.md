# Local workflow, routing and anonymous authentication checks

Verified November 7, 2026. Configuration/evaluation subtasks only; parent status remains **42/51 accepted**.

## Completed subtasks

- [x] Real local HTTP create, save, reread, explicit review skip, approval retry, exact export and history check. All 14 readiness/journey checks passed. Temporary servers stopped and disposable storage removed.
- [x] Explicit server Cloudflare route for `@cf/qwen/qwen3.8-27b` added to worker `config.json`, with environment-variable references only and no fallback for that exact model. Existing relay wildcard and writer/judge assignments preserved.
- [x] TDD: new repository-configuration regression first failed on the missing Cloudflare route; after configuration, 39 router/adapter/bootstrap tests passed.
- [x] Required guarded full backend unittest regression passed 594 tests. Worker production build passed (`index-BNgvHT40.js`, `index-BSGQF9u0.css`). Diff whitespace checks passed.
- [x] Real Supabase anonymous signup succeeded (HTTP 200), returned an ES256 access token, and passed the existing `SupabaseAuthenticator` issuer/JWKS/signature/claims verification as `hosted_verified`. Sign-out succeeded (HTTP 204). Tokens were kept in memory, never saved. One labelled anonymous verification identity remains in Supabase Auth; no hosted content was created.
- [x] Bounded live drafting check performed using fictional engineering material through the configured route. Successful texts were inspected against the fixture source.

## Live drafting observations

| Format | Result | Latency | Reported neurons |
| --- | --- | --- | --- |
| LinkedIn post | Strict schema and format validation passed; fictional framing and source facts preserved | 19.813 s | 304.6591 |
| X thread | Three separate segments, each within configured limit; source facts preserved | 17.547 s | 236.9091 |
| YouTube Shorts | Valid single segment with visual, zoom and pause cues; source facts preserved | 22.953 s | 316.7000 |
| YouTube long-form | Caller timed out at normal 30-second deadline | 30.000 s | Unknown |
| Remaining four formats / Council roles | Not run after timeout | — | — |

The LinkedIn diagnostic used a 60-second harness-only deadline; its actual response arrived within 20 seconds. Other corrected format checks used the configured 30-second deadline. These are individual observations, not latency/reliability distributions or publication-quality acceptance. The source requested concise output even for the long-form fixture; its timeout does not establish a general performance bound.

An initial measurement harness incorrectly rebuilt already-decoded HTTP responses while retaining Content-Encoding headers. Its reported schema failures are invalid as model-compatibility evidence and are explicitly marked that way in the diagnostic records. The harness was corrected to return the cached original response. Earlier timeouts remain diagnostic only. Corrected runs stopped on the first failure. Timed-out calls may continue consuming provider quota; their usage and remaining daily balance are unknown.

## Evidence

- `.orchestration/controller/direct/setup-local-api-journey.json`
- `.orchestration/controller/direct/supabase-anonymous-verification.json`
- `.orchestration/controller/direct/setup-routing-red.txt`, `setup-routing-green.txt`
- `.orchestration/controller/direct/setup-backend-unittest.txt`, `setup-production-build.txt`
- `.orchestration/controller/direct/setup-routing-source-hashes.json`
- `.orchestration/controller/direct/cloudflare-editorial-evaluation.json`, `cloudflare-editorial-remaining-formats.json`

Changed product sources: worker `config.json` (SHA256 `2D333B50ED7AF0D4C582F6BD6F1791922EA188D532A10CBBED3174938526EAC3`) and `tests/test_cloudflare_bootstrap.py` (SHA256 `5CA447AE3578609460F35959F5C3BBE20531C370DEB855EA2528A64873B589D7`). Existing uncommitted implementation was preserved. No commit, push or deployment occurred.

## Open tasks

- [ ] Rendered browser editing/approval/export, Back/Forward and accessibility checks. CUA discovery still reports local browser use disabled in Work settings; no alternate UI automation was used.
- [ ] Complete/review all eight live formats and Council; address observed timeout through a reviewed provider/timeout/reasoning decision before changing defaults.
- [ ] Final model assignments and actual per-operation provider metadata (remaining F02 scope). Local AI opt-in stays off.
- [ ] Durable shared guest budget, concurrency/rate-limit/quota behavior and remaining allowance (F04).
- [ ] Actual Google sign-in and app guest lifecycle, durable Postgres wiring, A/B isolation, transfer, hosted export/restart/recovery. Direct anonymous auth success does not accept these.

Next hosted prerequisite: select the supported Supabase Postgres connection mode and provision its server-only DSN/password in the eventual reviewed backend integration. The public browser key is not a database credential. No production migration was applied.
