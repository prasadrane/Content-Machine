# C40 and C41 acceptance

Accepted November 6, 2026 against the uncommitted implementation worktree at `C:/Users/mamat/Github/Content-Machine/.orchestration/worker`, branch `codex/workflow-implementation`, base `362814e1e0220cad84795be519bde264ead8262e`.

This review added acceptance tests and made one existing history test deterministic. Application implementation remained unchanged during acceptance.

## C40 — Council and distribution failures

| Acceptance requirement | Verified evidence |
| --- | --- |
| Quota/provider failure cannot return sample success | Real HTTP requests in demo mode simulate exhausted routes. Council returns 503 and distribution returns 502. Both seed-replay functions are asserted unused, diagnostics are redacted, and original anchor text reaches the adapter unchanged. |
| Failed review cannot mark content reviewed or approved | An owned review failure is persisted against its original request/item/input snapshot. No completed review or approval is created. A prior human approval and exact export remain usable. Retry returns the same failed outcome without another provider call. |
| Existing clients receive explicit errors | Actual Council and distribution domain clients propagate failed HTTP responses as ApiError, preserving status, response body and submitted input. |

Primary acceptance file is `tests/test_workflow_failure_routes.py`. Supporting coverage is in `tests/test_demo_mode.py`, `tests/test_workflow_writing_api.py` and `ui/src/api/domains.test.js`.

## C41 — Briefing and synthesis failures

| Acceptance requirement | Verified evidence |
| --- | --- |
| Title-only input cannot gain a confident sourced briefing through fallback | Unavailable/exhausted providers and malformed output raise a sanitized InterviewProviderError. The HTTP boundary exposes a failure. No substitute briefing is returned. |
| Typed notes survive failed synthesis | Engine tests preserve caller notes/answers and existing transcript bytes after exhausted or invalid model output. The interview UI retains exact typed notes after both briefing and synthesis fail, keeps retry enabled and never calls draft completion. |
| Manual drafting and explicit AI skip remain possible | The failed interview UI retains its manual continuation action. The integrated WorkflowTab journey still saves a manually written draft, records explicit review skip, requires human consent and exports exact approved text. |

Primary acceptance file is `tests/test_workflow_interview_failures.py`. Supporting coverage is in `tests/test_editorial_failures.py`, `tests/test_editorial_failure_http.py`, `ui/src/components/oracle/InterviewModal.test.jsx` and `ui/src/components/workflow/WorkflowTab.test.jsx`.

## Verification record

- Focused backend checks passed 30 tests, exit 0. Output is `.orchestration/controller/direct/c40-c41-backend-acceptance.txt`.
- Focused frontend checks passed 20 tests across three files, exit 0. Output is `.orchestration/controller/direct/c40-c41-frontend-acceptance.txt`.
- Required full backend unittest regression passed 540 tests, exit 0. Output is `.orchestration/controller/direct/c40-c41-unittest-final.txt`.
- The initial regression exposed a same-millisecond timestamp assertion in an existing history test. The test now advances an injected clock explicitly and retains its timestamp-change assertion. The initial failure is preserved in `c40-c41-unittest-regression.txt`.
- Exact source/test SHA-256 hashes are recorded in `.orchestration/controller/direct/c40-c41-source-hashes.json`. `git diff --check` passed.

Providers and browser APIs were mocked. All Python checks used the serialized production-storage guard and disposable storage. Hosted authentication, durable deployment, live provider behavior and rendered-browser validation retain their separate acceptance gates. C39 remains open for its deployment/storage requirements.

This acceptance added C40 and C41 to C00 through C12. Current totals and subsequent acceptances are recorded in [checkpoint status](checkpoint-status.md).
