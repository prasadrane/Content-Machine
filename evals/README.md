# Agent evals

Golden cases for the editorial agent (`content_machine/agent`). Each case in
`cases/` holds an item's material (notes, sources), the answers the author gives
when the agent asks, what must hold for the final draft (`expect`), and a
cassette of recorded model outputs.

```bash
python -m content_machine eval            # offline replay: deterministic, free, runs in CI
python -m content_machine eval --live     # same checks against the configured free providers
python -m content_machine eval --record   # also append the score to evals/history.jsonl
python -m content_machine eval --calibrate evals/labels.csv   # judge calibration (live)
```

Offline replay runs the real graph, HTTP endpoints, research loop, verbatim
quote check, grounding scoring and routing policy; only model responses come
from the cassette. It is a regression gate for agent logic, not a measure of
model quality. Live mode measures model quality on the same checks; route
expectations are skipped there because a real model can take a different path.

## Checks

| Check | Fails when |
| --- | --- |
| `terminates_ready` | The run does not end at "ready for your approval" (or the expected status) |
| `platform_limits` | The final text breaks the format's rules (for example a 280-character X post) |
| `no_banned_phrases` | A listed AI-tell phrase appears |
| `author_invariants` | A prohibited employer or employment claim appears |
| `draft_claims_grounded` | The grounding critic still lists unsupported claims at the end |
| `unsupported_facts_absent` | A fact the author never backed (for example an invented metric) appears |
| `supported_facts_present` | A fact the author did back is missing |
| `asks_author_when_needed` | The agent asks the author when it should not, or the reverse |
| `revision_budget` / `research_budget` | More drafts or researcher turns than allowed |
| `route_reasons` | The routing decisions differ from the expected sequence (offline only) |

The cases are hand-written scenarios with recorded outputs, not production
data. Start of a larger set: add a case for every bug the agent ships.

## Judge calibration

Label drafts you would and would not publish in a CSV with `text,label`
columns (`accept` or `reject`, at least 10 rows, 50 recommended), then run
`--calibrate`. The report gives each Council judge's best pass threshold,
accuracy and Cohen's kappa against your labels, and lists judges with kappa
below 0.2 as weak. Choosing the threshold on the same drafts is optimistic, so
re-check on fresh labels before changing the gate in `config.json`.
See `labels.example.csv` for the format.
