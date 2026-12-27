# C25 discovery review evidence

Reviewed implementation checkout: `.orchestration/worker`, 2026-11-07.
This records offline implementation checks plus the integrating parent's local
supervised public-feed probe. Deployed-host/browser gates remain in C50.
The graph excludes that checkout, so the review used exact worker-file reads.

| Criterion | Evidence |
| --- | --- |
| Enabled sources belong to the authenticated creator | `discovery.refresh` uses `settings.list_sources(..., enabled_only=True)`; dedicated domain and normal-app HTTP tests cover a second creator and a disabled source. |
| Real source metadata reaches the item | RSS/Atom XML fixtures run through the shared connector parser/HTML cleaner. Normal-app HTTP refresh returns the parsed URL/title/excerpt/retrieval timestamp, then explicit item create/save attaches the same reference. Neither refresh nor source metadata creates personal experience, interpretation, or working items. |
| Truthful retrieval states | Dedicated tests cover partial failures, title-only entries, empty feeds, unavailable history after 304, unsupported/bad metadata and absent fetcher. Normal-app tests exercise partial/title-only/empty/history states. No durable discovery history is claimed. |
| Safe runtime seam | `discovery_routes.runtime_fetcher` selects process-isolated RSS only for exact `CONTENT_MACHINE_WORKFLOW_DISCOVERY_RSS=1`; injected state always wins, including explicit `workflow_discovery_fetcher=None`. Authentication precedes retrieval. Default deployment performs no discovery networking. |
| Transport boundary | Existing tests verify public-IP pinning, DNS/redirect rejection including mixed answers and IPv6 transitions, TLS hostname verification, no forwarded conditional validators on redirects, byte limits, deadlines, DNS/parser concurrency bounds and URL-scoped explicit validators. |
| Process isolation | Existing real child-process tests verify credential/proxy environment removal, bounded input/output/concurrency, timeout kill/reap including delayed launches, and packaged child import plus private-address rejection without networking. |
| Durable conditional retrieval | Additive `workflow_discovery_cache` stores bounded syntax-checked ETag and HTTP Last-Modified only, scoped to owner/source/current URL/source revision. Reopened normal-app HTTP requests send validators; different creators and distinct sources sharing one URL remain isolated. Source edits invalidate lookup without altering settings CAS, attached evidence, or content history. A 304 remains `history_unavailable` because no item-history cache is claimed. |
| Cache failure independence | Normal-app tests force missing cache table, rejected writes and deferred request-commit failure. Feed items/status remain successful with separate `cache_warnings`; rejected cache writes/commits roll back. A successful 200 without validators removes stale conditional metadata. |

## Repairs and TDD evidence

- New normal-app HTTP test failed because the safe transport could not be selected at runtime. Added the explicit opt-in seam without changing `api/app.py`.
- New parser tests failed because HTML/non-feed XML and DTD documents were represented as successful empty feeds. Added root validation and encoding-independent DTD rejection before the shared parser.
- New Atom fixture failed because a leading `rel=self` link displaced the article URL. Removed non-alternate entry links before invoking the shared parser.
- Five new durable-cache HTTP tests failed before implementation (missing table and missing conditional headers). Added the narrow table migration and source-scoped lookup/write helpers. Extra tests cover same-URL sources, absent cache and stale-header removal.

Final guarded serialized command (Windows Python 3.11 executable):

```text
batch-test-runner.py --kind backend --worker c25 -- -m pytest tests/test_workflow_discovery_cache.py tests/test_workflow_discovery.py tests/test_workflow_discovery_http.py tests/test_workflow_safe_rss.py tests/test_workflow_safe_rss_process.py tests/test_workflow_migrations.py -q
```

Result: **59 passed in 15.15s**, zero failed. Log:
`.orchestration/controller/direct/ten-c25-focused.txt`.
Durable-cache red evidence: `.orchestration/controller/direct/ten-c25-cache-red.txt`.
The runner reported an existing pytest-asyncio default-loop-scope deprecation warning.
The shared full regression belongs to the integrating parent; it was not run here.

## Integration and open gates

Implementation files are worker-local `content_machine/workflow/discovery.py`,
`discovery_routes.py`, `safe_rss.py`, `safe_rss_process.py`, the narrow new cache
table in `workflow/migrations.py`, plus the focused test files listed above.
Existing router mounting remains in `workflow/routes.py`.
Keep all collaborators' staged/unstaged/untracked work intact; no commit or push
was made for this review.

The integrating parent reports a real supervised, unmapped public-feed read:
`tests/live_discovery_smoke.py`, `CONTENT_MACHINE_LIVE_DISCOVERY=1`, **1 passed in
6.45s**. `https://hnrss.org/newest?count=1` returned one parsed item at
`2026-11-07T16:38:53.922468+00:00`. Evidence:
`.orchestration/controller/direct/ten-discovery-live.txt`. This probe used the
disposable-storage guard and no mocks, models or account data. This worker did
not repeat that parent-provided live check or claim live conditional-cache
roundtrip verification.

The deployed host must support subprocess creation for the opt-in transport.
Leave networking off until deployment-specific review. Browser Use/Save,
provider/network failure behavior on the intended deployment and human content
review remain C50/human gates. Fixtures and local process checks do not establish
those deployment gates. Only validators are durable; no discovery item history
is invented or persisted, so `history_available` stays false.
