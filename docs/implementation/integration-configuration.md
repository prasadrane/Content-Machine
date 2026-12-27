# Integration configuration checklist

Keep secret values in local environment configuration or the deployment secret store. Share readiness and variable names in chat. The public frontend values are included in browser bundles.

## Supabase and Google sign-in

1. Create or select the Supabase project for Content Machine.
2. Enable Google as an Auth provider. Put the Google OAuth client ID and client secret in Supabase's provider configuration.
3. Configure Google's authorized callback using the exact callback URL supplied by Supabase. Add the intended app origins to Supabase's redirect allowlist.
4. Enable anonymous sign-in for guest sessions.
5. Prepare these frontend build values from the project's API settings.

| Variable | Value | Visibility |
| --- | --- | --- |
| `VITE_WORKSPACE_MODE` | `hosted` | Public |
| `VITE_SUPABASE_URL` | Project HTTPS origin | Public |
| `VITE_SUPABASE_ANON_KEY` | Public publishable or legacy anon key | Public |

The server also needs the project HTTPS origin and a Postgres connection string from the selected Supabase connection mode. Keep the database password server-only. The backend environment names and connection mode will be finalized with the durable repository integration. The current verifier uses the project's public JWKS and requires asymmetric signing. It does not need a JWT signing secret.

The Postgres migration and repository remain under review. Preparing the configuration does not enable hosted storage. Google and anonymous sign-in, ownership isolation and restart durability require live acceptance after integration.

## Cloudflare Workers AI

Prepare `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` on the server. Restrict the token to Workers AI on the selected account. Follow [the Windows credential setup](cloudflare-workers-ai-setup.md) for masked entry and Windows-protected local storage.

The reviewed route configuration supports `protocol: cloudflare_workers_ai`, `account_id_env: CLOUDFLARE_ACCOUNT_ID` and `api_key_env: CLOUDFLARE_API_TOKEN`. Select an explicit provider-native model ID after checking its current availability and free-plan eligibility. The Cloudflare adapter has offline coverage. Live inference and editorial quality remain pending.

## Existing model relay

The workflow can use the existing configured model router with server opt-in `CONTENT_MACHINE_WORKFLOW_AI=1`. Relay credentials stay in the environment variables referenced by `config.json`, including `ANTHROPIC_AUTH_TOKEN` for the existing Bearer-authenticated relay. Live model calls require their own explicit verification record.

## Completion record

Record project/configuration readiness, successful Google and guest sign-in, creator A/B isolation, transfer behavior, exact export, and deployment restart recovery. Record model identity, schema validity, grounding, latency and quota outcomes for live AI. Keep all credential values outside those reports.

### Configuration readiness — November 7, 2026

- [x] Supabase project created; healthy project observed in owner screenshot.
- [x] Google OAuth client/callback configured and Google provider saved (owner reported).
- [x] Anonymous sign-in enabled (observed in owner screenshot).
- [x] Supabase Site URL and redirect allowlist set to `https://content-creator-machine.vercel.app/` (observed in owner screenshot).
- [x] Three public Vite variables saved in Vercel Production as Config values (owner reported).
- [x] Cloudflare Workers AI Read/Edit token restricted to selected account (configuration screenshot); encrypted local controller credential saved.
- [x] Cloudflare token verification returned request success and active status during this setup.
- [x] Workers Free plan and 10,000-neuron daily allocation confirmed in account screenshots. Remaining daily balance has not been measured.
- [x] Evaluation candidate `@cf/qwen/qwen3.8-27b` identified. Official pricing lists neuron rates and does not list it among models requiring paid billing. No inference or quality acceptance is implied.
- [x] Ignored worker backend/frontend env files created and parsed; relay/Cloudflare server credentials present, separate local storage and trusted-local identity configured. Supabase public key subsequently populated and checked for presence without displaying it. See [local setup](local-environment.md).
- [x] Local backend/Vite startup and six HTTP readiness checks passed; temporary processes stopped. See [verification](setup-readiness-verification.md).
- [ ] Rendered browser/manual editing, approval and exact-export smoke check.
- [ ] Local Google redirect allowlist entry and actual local OAuth check.
- [ ] Asymmetric signing, server Supabase configuration, Postgres connection credentials and integrated durable repository validation.
- [ ] Successful deployed Google and guest sign-in; owner A/B isolation, guest transfer, exact export and restart recovery.
- [x] One bounded Cloudflare adapter inference passed with Qwen3.8-27B: strict fixture JSON/grounding, model identity, latency and returned token/neuron usage recorded in [verification](setup-readiness-verification.md).
- [x] Real local HTTP save/skip/approve/exact-export journey passed; explicit candidate Cloudflare route configured and tested. See [follow-up verification](local-routing-auth-verification.md).
- [x] Direct Supabase anonymous signup, ES256 token verification through the existing backend verifier, and logout passed. App guest lifecycle remains unverified.
- [x] Bounded fictional editorial drafting check recorded three validated formats and one normal-deadline timeout; this is evaluation evidence, not broad model acceptance.
- [ ] Cloudflare route/model wiring, broader editorial/schema evaluation, remaining quota and rate-limit/budget checks.
- [ ] Production deployment/build verification with the prepared environment.

These setup subtasks do not accept C38/C39/C45/C46/C48/C50 or change the 42/51 parent-checkpoint total. Hosted storage and live provider acceptance remain separate.

Official eligibility/pricing source checked during setup: https://developers.cloudflare.com/workers-ai/platform/pricing/

## Vercel database settings (hosted deploy)
- Direct host `db.<ref>.supabase.co` is IPv6-only; Vercel needs the **session pooler** (`aws-1-us-west-2.pooler.supabase.com:5432`, user `postgres.<ref>`). Set `CONTENT_MACHINE_DATABASE_MODE=session_pooler`. Live suites (81) passed through it.
- Database URL query: `?sslmode=verify-full&sslrootcert=/var/task/supabase/certs/supabase-root-2021-ca.crt`. The public Supabase Root 2021 CA ships in `supabase/certs/` and is bundled by `includeFiles` in the worker `vercel.json`. Path inside the function is unverified until a preview deploy runs.
