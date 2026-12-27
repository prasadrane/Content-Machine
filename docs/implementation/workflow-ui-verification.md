# Workflow UI browser verification (2026-11-08)

Method: headless Chromium (Playwright, Python) against the current worker build served by `.orchestration/controller/ui-smoke-server.py` (disposable storage, trusted local mode, AI off). Scripts: `.orchestration/controller/browser-verify.py`, `browser-verify-a11y.py`. Evidence JSON/screenshots: `.orchestration/controller/direct/browser-verification*.json`, `browser-*-export.png`.

## Results
- `browser-verify.py`: 20/20 at 1280px and 390px. Create → idea → draft → explicit review skip → approve → export; copy matches exactly (Windows clipboard returns CRLF, compared newline-normalised); downloaded file matches exactly; no horizontal overflow; interactive targets ≥24px; Tab order shows a visible focus indicator on all stops; reload keeps approved export; Back/Forward work; restoring a snapshot blocks stale Export URL; no console errors.
- `browser-verify-a11y.py`: 16/16 at 320px and at 200% root text size across list, new, settings, lessons, approve; every visible control has an accessible name/label; primary approve action reachable.
- Defect found and repaired: Lessons "Active preferences" header overflowed 110px at 320px/200% text; fixed with `flex-wrap` in `PreferencesPage.jsx`. Lessons tests 11/11; build `index-jRoiFZlU.js`.

## Not performed (keeps C49 open)
Real screen-reader pass, phone on-screen keyboard behaviour, discovery-source and own-notes journeys in the browser, real Google sign-in, deployed-build checks.

## Acceptance
C20 and C44 browser criteria met. C49 and C50 remain open.
