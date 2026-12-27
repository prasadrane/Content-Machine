# Ten-checkpoint acceptance

Accepted November 7, 2026: **C25, C30–C36, C42 and C47**. Scope: uncommitted `.orchestration/worker` tree, branch `codex/workflow-implementation`, original base `362814e1e0220cad84795be519bde264ead8262e`. Original task definitions remain authoritative. Totals: **42 accepted, 9 pending**. This is implementation acceptance, not release or deployed-host readiness.

## Criteria and evidence

| Checkpoint | Verified implementation and evidence |
| --- | --- |
| C25: real discovery attachment | Normal-app discovery tests parse actual RSS/Atom XML through the connector parser and HTML cleaner, preserve URL/title/excerpt/retrieval time, distinguish title-only/partial/empty/304 history-unavailable states, and create/attach owned work only on explicit create/save. Creator notes/experience remain separate. Parent independently reviewed public-IP pinning, every redirect, verified TLS, credential-free subprocess environment, deadlines/kill/reap and resource bounds. A real supervised public-feed read passed. Durable conditional validators are scoped to creator/source/URL/revision and never modify Settings CAS or evidence; rollback/cache failures preserve usable source results. See [C25 evidence](c25-review-evidence.md). |
| C30: selected-platform drafting | `test_workflow_format_acceptance.py` exercises mounted normal HTTP routes using the configured runtime with an offline model router. For all eight pairs, actual notes, source excerpt, interpretation, supplied draft and selected pair reach the model request. Returned artifacts remain proposals until explicitly saved. Existing writing API tests preserve input and persist honest failures/retries without a template fallback. |
| C31: Instagram caption | Distinct caption prompt/format registration; 2,200 configured Unicode-code-point cap before approval; grounded input and explicit no-invented-facts/metrics/experience instructions. Runtime availability follows explicit provider configuration. Normal HTTP matrix accepts, reviews, approves and exports caption text separately. |
| C32: Instagram Reel script | Independent Reel-script identity, prompt and visible text-script label. Script adapters require Visual Cue, Camera Zoom and Pause markers. Evidence-free numeric/benchmark sections are not forced. Matrix verifies independent version/approval/export rather than treating a caption as a script. |
| C33: X segments | Adapter/validator tests reject empty, malformed and overlong posts rather than silently shortening them. The HTTP matrix preserves ordered segment boundaries through approval, JSON export and exact joined download bytes. Existing ExportStage checks cover per-post copy, denial and digest mismatch. Review proposals now receive the same final-format validation, closing an injected-advice gap. |
| C34: YouTube short/long scripts | Separate IDs, labels and concise versus long-form prompts; production cues are structurally validated. The matrix uses evidence without invented benchmarks and verifies exact approved script bytes at export with no further model call. Legacy ID aliases remain explicit and existing Council/CLI behavior is unchanged. |
| C35: newsletter/generic scripts | Canonical registry and platform helpers retain explicit legacy mappings for newsletter and general short video. Labels identify a newsletter draft and a text script. The matrix validates both and creates linked adaptations with no inherited approval. Existing history/adaptation tests preserve old artifacts and explicit reapproval. |
| C36: exact owned review | One Council pass uses frozen owned context and anonymous draft input; operation snapshots preserve the original source/artifact/version. Raw scale is explicitly 0–10; normalized scores remain absent until owner-scoped calibration exists. Cross-owner HTTP review attempts make no model call. Existing context/writing/operation tests cover owner isolation, stale inputs, partial/quorum failures and late outcomes. Wording proposals remain separate from the scored artifact. |
| C42: honest wording provenance | Server-assigned proposal provenance distinguishes model_rewrite from deterministic_cleanup; old records default to unknown. A model failure can offer a validated, explicitly labeled local cleanup proposal, or preserve Council advice with an unavailable note when no useful cleanup exists. It never mutates a draft. Legacy wording results retain exact original input, record model/local-cleanup activity and always report authenticity_verified=false. UI labels show the actual source instead of treating burstiness as human/authentic verification. Existing explicit-acceptance tests create a new unapproved revision and retain prior approved snapshots. |
| C47: legacy isolation | Actual runtime inventory covers all 59 registrations: 29 workflow, 22 legacy, two public API, four docs, one static mount and SPA fallback. Hosted legacy routes are blocked before body parsing/dependencies/storage/models, including method variants. Unknown APIs correctly return 404. Composite A/B tests cover IDs, files, history, sources, profile, preferences, explicit model context, spoofed selectors and late results. Local supported paths remain separate. See [route audit](c47-route-isolation-audit.md). |

## Repairs discovered during acceptance

- Rejected malformed/non-feed XML and DTDs, including UTF-16 DTDs; selected Atom article links instead of self/enclosure links.
- Added safe RSS opt-in and durable owner/source/URL/revision conditional validators, including commit-failure handling that preserves valid feed results.
- Repaired unknown hosted API responses (404) while preserving early legacy-route denial (410).
- Added explicit model/local wording provenance, preserved exact legacy input bytes, replaced misleading wording-result labels, and validated Council proposal format constraints.

## Verification record

- Format/review/provenance focused backend: **54 passed**, `ten-formats-focused.txt`.
- Focused format/provenance UI: **53 passed** across six files, `ten-formats-ui-focused.txt`.
- Discovery/migration/transport/process/cache focused checks: **59 passed**, `ten-c25-focused.txt`.
- Legacy boundary/isolation focused checks: **70 passed**, `ten-c47-focused.txt`.
- Real local public-feed subprocess probe: **1 passed**, `ten-discovery-live.txt`. It retrieved and parsed one item from `https://hnrss.org/newest?count=1` at `2026-11-07T16:38:53.922468+00:00`; no account data or model request was sent.
- Full offline backend pytest: **705 passed**, exit 0; `ten-backend-pytest.txt`.
- Full required backend unittest: **575 passed**, exit 0; `ten-backend-unittest.txt`.
- Full frontend regression: **332 passed** across 68 files, exit 0; `ten-frontend-regression.txt`.
- Production build: passed, exit 0; `index-CP3Xd7ZL.js` and `index-BSGQF9u0.css`; `ten-production-build.txt`.
- Exact source/test/bundle hashes: recorded in `ten-source-hashes.json` after the final build, with source frozen through regression.

All evidence filenames refer to `.orchestration/controller/direct/`. Offline Python runs used the serialized production-storage guard and disposable storage. UI checks use isolated jsdom workers. The opt-in live RSS probe was separate from the offline suites. No live LLM quality, Cloudflare quota/latency, deployed subprocess compatibility, hosted auth/Postgres persistence, browser/mobile/screen-reader or release readiness is claimed. Those remain in the nine other checkpoints. Default RSS networking stays disabled until deployment-specific enablement is verified; explicit injected disablement is honored.
