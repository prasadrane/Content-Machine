# Ten-checkpoint execution packet

November 7, 2026. Targets: **C25, C30–C36, C42 and C47**. Start: 32 accepted, 19 pending. All ten are now accepted; totals are **42 accepted, 9 pending**. See [acceptance evidence](ten-checkpoint-acceptance.md). Original checkpoint criteria remain in `workflow-tasks.json`.

## Owned packets

| Packet | Ownership | Gate |
| --- | --- | --- |
| Format integration, C30–C35 | Integrator: generation adapters/registry and dedicated format tests | Normal mounted HTTP journey for all eight canonical pairs: exact owned source/context, proposal separate from supplied draft, explicit acceptance, review, human approval, exact text/segment export and separately approvable adaptation. Invalid/provider-failed output never becomes a successful template. |
| Review/provenance, C36/C42 | Integrator: workflow review/runtime/proposal schema; legacy humanize result/transformer; wording UI and tests | Exact frozen owned input, explicit raw versus normalized basis, creator isolation, validated proposals, local/model provenance, no authenticity claim, new approval required after acceptance and useful manual/failure route. |
| Discovery, C25 | Focused worker: discovery routes/domain, safe transport/process, narrow validator-cache migration and dedicated tests | Real RSS/Atom parsing, owner/enabled-source isolation, safe opt-in transport, conditional validators scoped to owner/source/URL, explicit attachment and honest partial/304/history states. Parent independently reviews transport and performs a supervised public-feed smoke. Deployment-host enablement remains separate. |
| Legacy isolation, C47 | Focused worker: legacy middleware and dedicated tests/audit | Enumerate actual registrations; deny global legacy APIs before dependencies/handlers in hosted mode; preserve local callers, unknown API 404 and static SPA behavior. Verify A/B selectors and late outputs. Hosted auth/database provisioning remains separate. |

These are bounded child packets with concrete file ownership; shared integration, tracker updates, production build and final regression belong to the integrator. Workers use fresh short context, preserve others' edits, and never commit, publish or contact external services.

## Verification order

1. Reuse existing passing coverage; add failing regressions only for demonstrated gaps.
2. Workers run focused guarded checks through the serialized wrapper. Parent reviews their actual source and evidence.
3. Integrator runs combined format/review/provenance checks and focused UI checks.
4. Once writes settle, run one shared full backend pytest, required unittest discovery, frontend regression and production build. Keep logs outside product source.
5. Record exact source hashes, criterion mapping and all external limitations. Update queue/checklist/resume/counts together only for accepted checkpoints.

Browser C20/C44/C49 and hosted C38/C39/C45/C46/C48/C50 are not silently substituted into this packet. They remain pending until their actual gates pass. Live model quality is distinct from offline format/operation contract acceptance.
