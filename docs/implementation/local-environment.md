# Local environment setup

Prepared November 7, 2026 for the existing implementation checkout. This is configuration preparation, not hosted or live-provider acceptance.

## Files

- `.orchestration/worker/.env`: server-only relay and Cloudflare credentials, trusted-local workflow identity, and separate storage under `.orchestration/controller/local-app-data`. Existing main-checkout `.env` was preserved; its relay configuration was copied into the worker file.
- `.orchestration/worker/ui/.env`: public frontend values. Supabase origin and public key are populated. Do not place server secrets in this file.

Both files are ignored by the worker repository. They are plaintext local files; the encrypted controller credential remains available separately. Do not log or commit their contents. Keep the generated local owner ID stable to retain access to local work.

## Run locally

In one PowerShell terminal:

```powershell
Set-Location 'C:\Users\mamat\Github\Content-Machine\.orchestration\worker'
python -m content_machine serve --host 127.0.0.1 --port 8080
```

In another terminal:

```powershell
Set-Location 'C:\Users\mamat\Github\Content-Machine\.orchestration\worker\ui'
npm run dev -- --host 127.0.0.1 --port 5174 --strictPort
```

Open `http://127.0.0.1:5174/`; Vite proxies `/api` to backend port 8080. Backend health is `http://127.0.0.1:8080/api/health`. Restart each server after changing its environment file. Existing process environment variables take precedence over dotenv values.

## Current boundaries

Frontend mode is `local`, paired with the backend's `trusted_local` mode. This allows local manual workflow checks without Supabase sign-in. AI and RSS opt-ins are off. Cloudflare credentials alone do not select the provider; model and route configuration still belongs to the implementation/evaluation packet. A separate explicitly live adapter check passed one synthetic extraction with `@cf/qwen/qwen3.8-27b`; see [verification](setup-readiness-verification.md).

For later local Google OAuth checks, add `http://127.0.0.1:5174/` to Supabase's redirect allowlist and coordinate the frontend hosted mode with reviewed backend auth/storage wiring. Keep the deployed Vercel URL as the Supabase Site URL. Do not treat successful sign-in alone as storage, isolation, guest transfer or restart acceptance.

Offline tests must continue using the guarded serialized test runner documented in `current-resume.md`, which blocks real env/credential access. Never run tests against this local development storage.

## Setup verification

The installed dotenv parser successfully parsed both files. Status-only checks confirmed server credentials present, separate storage configured, trusted-local identity present, frontend local mode, live AI off and no server credential names in the frontend file. The owner subsequently supplied the Supabase public key; a status-only file check confirmed one populated key entry and rejected the secret-key prefix. That check does not establish key validity or successful sign-in. Git ignore checks passed for both files. Subsequent backend/Vite startup and six real HTTP readiness checks passed, and one separate synthetic Cloudflare adapter inference passed. The temporary servers were stopped. Rendered browser/manual workflow and hosted integration remain unverified; see [verification](setup-readiness-verification.md).
