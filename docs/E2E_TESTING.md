# E2E + visual + API-fuzz testing

Three free CI jobs cover the runtime surface end-to-end. None require
paid services.

| Layer | Tool | Cost | Workflow |
|---|---|---|---|
| User-flow E2E | Playwright | Free, OSS | `.github/workflows/journey.yml` |
| Visual regression | Argos + Playwright | Free tier (5,000 screenshots/mo) | `.github/workflows/visual.yml` |
| API contract fuzz | Schemathesis | Free, OSS | `.github/workflows/api-fuzz.yml` |

## 1. Playwright journey

Spec: `tests/journey-onboarding.spec.ts`. Drives the live Flask app
(`http://localhost:5001`) through:

1. landing page renders
2. `/signup` accepts a fresh teacher account (timestamped email)
3. signup redirects to `/verify/<id>`
4. `/api/students` rejects anonymous calls

Each run uses a unique email so concurrent CI runs do not collide.

Run locally:

```bash
# in repo root
source venv/bin/activate
pip install -r requirements.txt
npm install
npx playwright install --with-deps chromium
npm run test:journey
```

## 2. Argos visual regression

Spec: `tests/visual-regression.spec.ts`. Captures `/`, `/pricing`,
`/login` at three viewports (mobile/tablet/desktop) — 9 screenshots
per run. Argos compares against the baseline on `main` and posts a
PR comment with a side-by-side diff.

### One-time setup (5 min)

1. Sign up at https://app.argos-ci.com with the GitHub account that
   owns this repo.
2. Install the Argos GitHub App on the repo
   (`https://github.com/apps/argos-ci`).
3. In Argos project settings, copy the project token.
4. In GitHub: Settings -> Secrets and variables -> Actions ->
   New repository secret -> name `ARGOS_TOKEN`, paste the value.
5. Push a PR; the `Visual regression` check appears.

### Why we self-skip when token missing

The workflow gates on `ARGOS_TOKEN` so contributors who don't have it
configured don't get spurious failures. First push after setup will
upload the baseline.

### Free-tier budget

5,000 screenshots/month. Current burn: 9 per run. Even at 50
PRs/week + nightly main builds, monthly usage is < 2,200. Comfortable
margin.

## 3. Schemathesis API fuzz

Spec: `openapi.yaml` is the source of truth. Schemathesis generates
random valid AND adversarial payloads for every declared endpoint and
asserts:

1. Response matches the schema.
2. No request returns 5xx.
3. Auth-required paths reject anonymous access.

Run locally:

```bash
pip install -r requirements.txt   # picks up schemathesis
# Boot Flask in another terminal:
FLASK_SECRET_KEY=test python -m flask --app app run --port 5001
# Then:
schemathesis run --base-url http://localhost:5001 \
  --checks all openapi.yaml
# Or via pytest:
pytest -q tests/test_schemathesis.py
```

### Adding new endpoints

When you add or change a JSON route, update `openapi.yaml` in the
same PR. An undeclared route is an unfuzzed route.

### Drift between code and spec

Schemathesis itself is the alarm. If a response shape no longer
matches the schema, CI fails with a diff. Either update the spec
(if the new shape is intentional) or fix the code (if it's a bug).

## Triage runbook when CI fails

| Failure | Likely cause | Fix |
|---|---|---|
| `Visual regression` -> diff on `/` | CSS / template change | Click "Approve" in Argos UI if intentional, or revert |
| `E2E journey` -> signup redirect timeout | Flask boot too slow | Bump the boot loop in `journey.yml` |
| `API fuzz` -> 500 on `/api/auth/reconcile` | Bad input handling | Add request-body validation |
| `API fuzz` -> response shape mismatch | Spec drift | Update `openapi.yaml` |
