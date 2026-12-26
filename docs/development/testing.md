# Test strategy

From `apps/web`, run `npm.cmd test -- static-preview` for file selection, failure recovery and keyboard interaction. With the rebuilt Compose web service healthy, run `npm.cmd run e2e -- static-preview` to verify frame rendering, commit-pinned stylesheet requests and viewport fit at both browser sizes. Browser responses use fixtures without customer credentials.

## Local image evidence

From the repository root, run these checks with a local Docker default context supporting OCI export.

```powershell
Push-Location apps/api
try {
    $env:CP_TEST_OCI = '1'
    uv run --locked python -m pytest -p no:cacheprovider ../builder
    if ($LASTEXITCODE -ne 0) { throw 'Builder checks failed' }
} finally {
    Remove-Item Env:CP_TEST_OCI -ErrorAction SilentlyContinue
    Pop-Location
}
```

The opt-in smoke test builds a fixed scratch image twice without cache or networking and verifies the manifest, config and layer hashes. It never starts the image or accepts repository input. The four builder unit tests stub Docker calls. Neither suite certifies isolation for customer code or a successful vulnerability scan.

## Signed-in deployment rehearsals

Run `.\scripts\test-rehearsals.ps1` from the repository root with Docker Compose supporting `!override`, web dependencies and Playwright Chromium installed. Keep loopback port 3310 free. The script builds a uniquely named Compose project with temporary PostgreSQL and Redis storage, runs desktop and mobile tests and removes the project in a finally block. The normal stack can stay running.

The browser intercepts the Google authorization navigation and returns the local challenge to the callback. Only the disposable API mounts the matching test exchange. The application handles state, session cookies, CSRF, workspace permissions and all deployment requests. The actual Celery worker advances the queue. This test cannot establish whether live Google consent or token validation works.

Desktop and mobile intercept the GitHub wizard endpoints with fixture responses to verify keyboard review, pinned downloads, unavailable builder state and branch failure recovery. The desktop test uses the host Docker CLI to select exactly one worker by disposable project and service labels. After the analyzing event it kills that container, reloads history twice across a four-second outage and restarts the worker. The mobile test runs uninterrupted. Both require one queue event followed by all seven simulation stages in order, persistent cancellation and two completed releases eligible for rollback after reload.

This exercises process loss between committed stages. The PostgreSQL savepoint test separately covers rollback of an uncommitted stage. The normal `npm.cmd run e2e` suite stays independent of this fixture.

Run from the repository root after Windows setup. In PowerShell check each exit code, especially when running commands in sequence. CI fails on the first failed check.

## Backend

```powershell
Push-Location apps/api
uv sync --locked
uv run --locked ruff check . ../worker
uv run --locked ruff format --check . ../worker
uv run --locked mypy
uv run --locked python -m pytest -m "not integration"
uv export --locked --no-dev --no-emit-project -o "$env:TEMP\cloudpilot-runtime.txt" --quiet
uvx pip-audit --require-hashes --disable-pip -r "$env:TEMP\cloudpilot-runtime.txt"
Pop-Location
docker compose run --rm --build tests
docker compose --profile test stop test-db
```

The test service always targets the disposable test-db PostgreSQL service and Redis DB 15. Run one suite at a time. The suite upgrades, checks metadata drift, drops the bootstrap schema, upgrades again and runs all tests. Never point it at a persistent database. Tests cover success, outages, redaction, foreign keys, role/status checks, scoped uniqueness and duplicate requests. Coverage must be at least 85%. Test new invariants with positive and negative cases.

To generate a new migration, first apply existing revisions to test-db. Rebuild tests after changes to metadata. From the root on Windows use the following with Docker Desktop file sharing enabled.

```powershell
docker compose run --rm --build tests alembic upgrade head
docker compose run --rm -v "${PWD}/apps/api/migrations:/srv/api/migrations" tests alembic revision --autogenerate -m "describe change"
```

Review SQL, names, indexes, upgrade, downgrade and data preservation. Format and run the full suite before applying migrations to development. Alembic cannot infer every change. Inspect constraints manually.

## Frontend

```powershell
docker compose up -d --build --wait
Push-Location apps/web
npm.cmd ci
npm.cmd audit --audit-level=high
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run format:check
npm.cmd test
npx.cmd playwright install chromium --only-shell
npm.cmd run e2e
Pop-Location
```

Compose builds the standalone production artifact. Vitest covers the server contract and React Testing Library interaction. Chromium uses desktop and touch-enabled mobile viewports. Test navigation, command search, theme persistence, role-based selectors, focus return, empty filters, recovery and real readiness. Inspect screenshots and failure traces in `apps/web/test-results`. Browser tests and local fixtures must never contact real identity, GitHub or cloud services.

## Gates

The workflow in `.github/workflows/ci.yml` scans Git history with Gitleaks and checks dependencies, builds and browser flows. For local scans after the first commit run `docker run --rm --network none -v "${PWD}:/repo:ro" ghcr.io/gitleaks/gitleaks:v8.30.0 git --redact /repo`. A clean scan does not replace code review. Add tests for CSRF, identity, authorization, concurrency, retries, resource limits, accessibility and rollback as those features are introduced.

## Phase 4 checks

The API suite runs with test-only provider responses. It tests issuer and subject uniqueness, browser binding, one-time state, claims checks, session deadlines, account ownership, CSRF, rate limits, profile edits, link changes, audit recording and membership removal. Tests do not contact Google. The browser suite covers the public account page, loading, service recovery, rejected anonymous edits and cancelled callbacks. Component tests exercise signed-in controls using isolated fixtures. The production image includes no fixture sign-in route.

Live provider consent, certificate retrieval and successful callback delivery through a real browser remain separate integration gates. Follow the [optional setup checklist](../security/authentication.md) only with approval.

## Phase 5 checks

The Compose suite seeds a phase 4 user in test-db, upgrades to phase 5, checks for exactly one personal owner membership and verifies rollback preserves the user. It then recreates the latest schema and exercises team permissions, lifecycle and expiry. Component tests use signed-in fixtures to verify workspace selection and role confirmation. Chromium verifies the signed-out boundary. A live two-account Google walkthrough remains pending.

## Static site and branch acceptance

Use the disposable browser script above. Desktop selects apps/web/tests/fixtures/site as a directory and checks nested CSS and JavaScript in another tab. Mobile selects a single HTML file. A second unauthenticated browser must receive 403. Both checks retain project selection across refresh.

From apps/api run `uv run --locked python -m pytest -p no:cacheprovider tests/test_sites.py tests/test_development.py`. GitHub writes are mocked. Validate any live branch creation or merge separately on an approved disposable repository. Never use production credentials in the suite.

The test_github_zip regression covers a gallery asset with parentheses, an archive exceeding the direct upload cap and rejection above the GitHub extraction limit.

## Operator static build and release checks

From the repository root on Windows with a local Docker Desktop context, run the following to test a previously reviewed public commit.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/test-static-build.ps1 -Repository prashanth9894/Ocean-Cup -Commit 7da8fd390fc04a1248e2c5937ee9044ad44b1a07
```

The script builds a fixed NGINX recipe against a filtered static directory. It runs a temporary loopback container, compares each served file by SHA-256 and removes the container and test image. It retains the generated files under the reported temporary path. It cannot run a custom repository Dockerfile. Missing assets referenced by HTML require a separate browser check.

Only after explicit approval, use the provider's [direct upload workflow](https://developers.cloudflare.com/pages/get-started/direct-upload/) for the public subdirectory alone. Verify the production hostname and commit. For an existing Pages project the tested CLI version is Wrangler 4.58.0. Keep provider login outside Compose. To display a verified release, set PAGES_RELEASES in the ignored root .env to JSON like the following and recreate the API service.

```dotenv
PAGES_RELEASES='{"11111111-1111-4111-8111-111111111111":{"repository":"example/site","hostname":"example.pages.dev","commit":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}}'
```

Run browser suites separately to avoid output collisions. The regular Playwright suite checks sidebar navigation, the production link and exact Dockerfile download name. The signed-in disposable stack checks archive and restore with a test project.

## Private static hosting

Run `node --test infrastructure/preview/worker.test.mjs` from the root and the API hosted preview tests. Validate both workflow templates with actionlint. For an approved deployment, verify anonymous denial on the root, an asset and /_access before enabling the signed handler and again afterward. Sign in from the configured origin, open the site through Projects and compare X-Preview-Commit with develop. Repeat in a fresh browser profile without a grant and after ten minutes. Never record grant values or cookies.

For release, restrict the GitHub production environment to main. Configure CLOUDFLARE_ACCOUNT_ID and a Pages-scoped CLOUDFLARE_API_TOKEN as environment secrets and PAGES_PROJECT as a variable. Require PR approval on main. Verify the exact head has a successful develop push check and a current approval before merging. An absent approval decision blocks publishing. Verify deployed bytes against the merged tree.

## Two-branch local runner

From apps/api run `uv run --locked python -m pytest -p no:cacheprovider ../builder/test_builder.py ../builder/test_pair.py`. From apps/web run `npm.cmd run e2e -- local sidebar`. Follow the [disposable demo](college-demo.md) to test real Docker builds and local-only sharing. Never promote a personal or customer branch as a fixture.

## Local agent acceptance

Run the API Compose tests against the disposable PostgreSQL database. The integration case uses Redis and a test-only authenticated session. From apps/api run uv run --locked python -m pytest ../builder/test_agent.py ../builder/test_builder.py ../builder/test_pair.py. For desktop and mobile sign-in tests with a real disposable Docker deployment, run from the root in PowerShell.

~~~powershell
$env:CP_DOCKER_TEST = '1'
try { .\scripts\test-rehearsals.ps1 } finally { Remove-Item Env:CP_DOCKER_TEST }
~~~

The desktop case starts an agent on a temporary local Git fixture, opens the actual develop URL, stops it and disconnects. No published repository is involved. The Windows folder chooser and interactive hidden prompt need a separate manual check. Do not record pairing codes, session tokens or private terminal output.

## Graduation regression checks

On an empty disposable Campus Seats stack at port 8188 run `python demos/campus-seats/smoke.py` from the workspace root. Expect three bookings and seven conflicts. Use one fresh X-Visitor UUID on both stacks, PUT /api/events/1/seat on develop only, GET /api/events on both and confirm only develop reports reserved for event 1. DELETE the test booking in cleanup. Verify the Orbit search and Campus Seats booking filter appear only on develop at 375 and 1440 pixels.

For paired startup use a disposable main clone. Build both slots, commit and rebuild develop, verify main stays unchanged, promote the full tested SHA and verify both healthy revisions match. Run pair.ps1 with clean afterward. test_pair.py covers stale, untracked and staged development edits.

## Paired Campus Seats launcher - 2026-12-25

Run the [paired Campus Seats walkthrough](graduation-plan.md#paired-campus-seats-launcher) on a disposable clone. Check six healthy containers. Record main container IDs, reserve on develop, rebuild develop with an HTML marker and check that the booking survives, the marker is absent from main and main IDs are unchanged. Cancel and use campus-down. From apps/api run uv run --locked python -m pytest ../builder for profile refusal tests. Set CP_TEST_OCI=1 for the Docker smoke test.

## Campus Seats dashboard - 2026-12-26

For Campus Seats, stop the disposable develop database and confirm the next pulse removes the develop URL while keeping main healthy. Verify Deploy develop with Enter and reject main commands.
