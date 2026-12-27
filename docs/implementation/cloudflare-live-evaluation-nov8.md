# Cloudflare low-reasoning editorial evaluation — November 8, 2026

Status: one bounded live attempt completed with a timeout. No format or Council quality acceptance is established; no parent checkpoint is accepted by this record.

The opt-in controller harness uses `@cf/qwen/qwen3.8-27b` with explicit `reasoning_effort=low`, a 2,000-token output ceiling and the existing 30-second request deadline. It begins with the long-form script that timed out in the earlier default-reasoning run, then attempts all eight supported format pairs. It stops after the first format failure. If all eight pass, it attempts one experimental four-role Council pass with the same Cloudflare model. Repository writer/judge assignments remain unchanged; the normal max/flash relay Council is outside this experiment.

The source is one explicitly fictional report-queue/idempotency exercise, at most 180 requested output words, with no measured business, cost, latency or throughput claims. Generated text requires direct grounding/editorial inspection; passing Pydantic and format checks alone does not establish quality.

The harness allows at most 12 actual HTTP requests and 7,500 locally metered or conservatively reserved neurons. Before dispatch it reserves an upper bound from the actual serialized payload bytes plus 512 framing tokens per message and the full output token ceiling. The reviewed rates are $0.45/M input tokens, $3.20/M output tokens and $0.011/1,000 neurons. Unknown usage retains its full reservation. Request and provider-reported model identities are recorded separately. The account's remaining daily allocation is unverified; the local evaluation cap is not a claim about remaining account quota. The in-memory router permits only the selected Cloudflare route, with no alternate or paid fallback.

Official references: [model parameters and pricing](https://developers.cloudflare.com/workers-ai/models/qwen3.8-27b/), [Workers AI pricing and free allocation](https://developers.cloudflare.com/workers-ai/platform/pricing/). The model page lists `low`, `medium` and `xhigh` reasoning settings. The production default is unchanged.

Evidence will be recorded in ignored `.orchestration/controller/direct/cloudflare-editorial-low-nov8.json`; it contains only the synthetic fixture, generated responses and redacted request/usage metadata, with no credentials.

## Observed result

The long-form YouTube script was attempted first through the native Cloudflare route with explicit low reasoning. It did not return an HTTP response to the evaluation harness before the 30-second deadline; the format call failed after **30.016 seconds**. Exactly one provider attempt was dispatched. The harness stopped after that first failure, so the other seven formats and the experimental four-role Council were not executed.

The requested model was `@cf/qwen/qwen3.8-27b`. A provider-reported model identity, HTTP status, completion reason, generated text and token/neuron usage were **not observed**. The outstanding conservative reservation is **731 neurons**. Actual provider completion and consumption remain unknown; a caller timeout does not establish cancellation or zero usage. The initial console summary printed zero settled usage while the request remained outstanding. The evidence now explicitly includes the 731-neuron outstanding reservation, annotated after the run; future harness summaries include both settled usage and outstanding reservations.

No generated text exists to inspect for grounding, fabricated metrics, fictional framing, useful content or style in this attempt. Earlier successful format fixtures remain separate historical evidence; they are not low-reasoning results from this run. Low reasoning has therefore **not demonstrated a fix for the earlier long-form timeout**. No production model, route or timeout default was changed, and the normal relay Council was not evaluated here.

Before this live request, two offline harness checks passed for the payload-derived reservation, request-count ceiling and cached-response instrumentation. An additional offline accounting regression now covers outstanding native requests at process exit. These guard checks do not establish provider response quality. Broad eight-format/Council acceptance remains open.
