# CloudPilot project status

## EKS dev deployment and teardown - 2026-12-26

Deployed CloudPilot to `cloudpilot-dev` (`us-east-1`, profile `cloudpilot`, namespace `cloudpilot-system`) with immutable ECR tag `1360678-20261226144835`, verified live HTTP health, and then destroyed all 40 Terraform resources on user approval.

- Fixed EKS blockers before rollout: copied `ecr_agent.py` and switched to numeric `USER 10002:10002` in `apps/builder/Dockerfile`; added explicit `runAsUser`/`runAsGroup` (`1000` web, `10001` api/worker/migrate, `10002` builder) and lowered dev CPU requests across `infrastructure/k8s/*.yaml` to fit the single `t3.medium` node; aligned `cloudpilot-ingress` port to `80` in `web.yaml`; added `timeoutSeconds: 10` and `grep -q pong` to the Celery readiness probe in `worker.yaml`; updated `scripts/deploy-eks.sh` to default `AWS_PROFILE=cloudpilot`, target `--context cloudpilot-dev`, generate unique immutable tags when the working tree is dirty, parse `.env` safely without `source`, and wait on all four deployments.
- Fixed RDS/Redis connectivity by adding two `aws_vpc_security_group_ingress_rule` resources in `infrastructure/terraform/envs/dev-eks/network.tf` allowing TCP `5432` (RDS) and `6379` (Redis TLS) solely from the EKS-managed cluster security group (`terraform fmt -check`, `terraform validate`, saved `tfplan` approved and applied: `2 added, 0 changed, 0 destroyed`, using `aws configure export-credentials --profile cloudpilot --format env`).
- Verified live rollout before teardown: `job/migrate-1360678-20261226144835` Completed; `api` (2/2), `web` (2/2), `worker` (1/1, Celery ping over Redis TLS), and `builder` (1/1) Running with 0 restarts; Classic ELB returned `GET /` `200`, `GET /dashboard` `200`, and `GET /api/ready` `200 {"status":"ready","postgres":true,"redis":true}`.
- **Destroyed after user approval (`approve destroy`)**: deleted K8s `ingress/cloudpilot-ingress` and `service/web` (removing the Classic ELB), deleted image `1360678-20261226144835` from `cloudpilot-api`, `cloudpilot-web`, and `cloudpilot-builder` (the artifacts S3 bucket was already empty), and destroyed all 40 resources via saved Terraform plans (first run timed out on the 15-min exported `aws login` token after deleting RDS, Redis, S3, ECR, and the node group; destroyed `aws_eks_cluster.main` first to release its 4 ENIs and avoid IGW deadlock, then destroyed the remaining 17 resources). `terraform state list` is now empty, AWS `us-east-1` checks returned empty for EKS/RDS/Redis/ELB/VPC, and temporary plan files were removed.
- Local verification run before pivoting to EKS: `docker compose config --quiet && docker compose up -d --build --wait` succeeded via `sg docker` (all 5 services healthy; `http://127.0.0.1:8100/ready` and `http://127.0.0.1:3100/api/ready` both returned ready). Disposable Compose API suite (`docker compose run --rm --build tests`) passed `alembic upgrade head`, `alembic check`, `alembic downgrade base`, backfill, and **150/150 tests at 89.45% coverage** (`test-db` stopped afterward). Non-Docker checks also passed: 134 API unit tests, 25 builder tests (1 skipped), Ruff lint/format (83 files), mypy (37 files), 32 web unit tests (14 files), ESLint, TypeScript typecheck, and Prettier. Playwright Chromium headless shell was installed (`~/.cache/ms-playwright`), but the signed-in desktop/mobile browser rehearsal check was not run after pivoting to EKS.
- Unresolved items: `default` AWS profile still has invalid static keys (`InvalidClientTokenId`) — use `AWS_PROFILE=cloudpilot` (and `aws configure export-credentials --profile cloudpilot --format env` for Terraform); if redeploying to EKS later, configure a real domain, ACM cert, AWS Load Balancer Controller (replacing Classic ELB), `WEB_ORIGIN=https://<domain>` (required for OAuth), an isolated BuildKit/CodeBuild runner for `builder`, and `K8S_TOKEN` handling. Also note `network.tf` creates an implicit dependency on `aws_eks_cluster.main`, so future `terraform destroy` runs work cleanest if `aws_eks_cluster.main` completes before `aws_internet_gateway.igw`.
- Exact next tasks: (1) Local follow-up from Campus Seats dashboard: run the signed-in desktop and mobile browser pairing/rebuild suite (`CP_BROWSER_TEST=1` / `CP_DOCKER_TEST=1` on a disposable Compose stack). (2) Only when re-authorized for AWS: re-plan and re-provision `dev-eks` with HTTPS/ALB/domain improvements.

## Campus Seats dashboard - 2026-12-26

The operator can opt in to Campus Seats health reporting and develop builds. Verified six Docker services through the agent snapshot and API model. Stopping the disposable develop database removed its URL while main stayed available. Passed 23 builder tests and 32 web tests including keyboard activation, plus targeted API validation. Full API suite and Compose rebuild results were unavailable after the session changed. CloudPilot was stopped at the last check. Next task - rebuild locally, repeat disposable API checks and verify signed-in pairing and rebuild on desktop and mobile.

## Paired Campus Seats launcher - 2026-12-25

A disposable local clone launched six healthy containers. A committed develop-only HTML edit survived deployment, a test booking persisted on develop only and main container IDs stayed unchanged. Removed test stacks, images and volumes. Passed 83 API unit tests, 22 builder tests including BuildKit and 31 web tests. Web typecheck, lint, Ruff and API/worker mypy passed. Authenticated browser and full integration suites were not rerun. Next task - report both service stacks and their health through the authenticated local agent before adding dashboard controls. No AWS work.

## Local development pairs - 2026-12-25

11 builder tests passed and Ruff checks passed. A disposable Docker pair kept main unchanged during development, promoted the tested commit to healthy main and was cleaned up. Agent startup selection was mocked, live authenticated pairing was not repeated. Next task - extend paired launch to the reviewed Campus Seats profile with separate databases.

## Graduation examples - 2026-12-25

[Plan and repositories](development/graduation-plan.md). Verified both remote branches for each example and four local HTTP 200 responses in Chromium. Orbit uses the local pair runner. Campus Seats uses separate Compose stacks. A develop reservation left main unchanged and was removed. Capacity, persistence after restart and disposable migration up/down/up checks passed. No cloud resources provisioned.

Next task - add a reviewed Campus Seats profile to local project detection with refusal tests for unsafe manifests before implementing multi-service launch.

## Community readiness review — 2026-12-22

Documentation-only review: README preview boundaries clarified, community and reporting guides and contribution templates added. See [public roadmap](community-roadmap.md) for outstanding gates and CI recommendations. Historical verification entries below remain historical; the repository now has a GitHub remote. No runtime tests were rerun for this review. License, live provider verification, customer build isolation and production release remain pending. Next: maintainer review of the documentation PR and license decision.

Updated 2026-12-25 - Local Docker controls in Projects

## Resume here

The [local agent](development/local-agent.md) pairs a trusted Git root with an authenticated project session. Projects shows health, branch heads, deployed commits, recent actions and lifecycle controls. Local branches is an offline snapshot reader. Google sign-in now leads to Projects. Search and refresh only appear when there are projects to manage. The cleanup removed generated logs and preserved project files.

Verification on Windows Docker Desktop included 143 API tests (89.80% coverage), eight builder and agent tests, 31 web unit tests, 26 general Chromium checks and two disposable signed-in browser scenarios. Desktop performed a real Docker deploy, opened the app, stopped it and disconnected. All ten routes returned HTTP 200 with no horizontal overflow at 375 and 1440 pixels. Both local demo endpoints returned HTTP 200. Ruff, mypy, TypeScript, ESLint, formatting on changed web files and the Compose production build passed. No schema change or external deployment.

Next task is to exercise the interactive Windows folder chooser and hidden code prompt with the owner's Google login. The disposable test used a fixture identity and passed the test-only code directly to the agent. The UI shows deployment events. Runtime log content remains host-only. Remote Git updates require an explicit local fetch and checkout. See [decision 4](architecture/decisions/0004-local-agent.md).

## Earlier local branch demo

See [demo instructions](development/college-demo.md) and [report](development/college-report.md). Real loopback tests passed for HTML, FastAPI and Node, including a failed candidate, wrong tested SHA, local fast-forward, rollback, stop and start, stats and cleanup. Chromium opened both current demo endpoints with HTTP 200. Browser snapshot checks cover invalid inputs and mobile layout. Seven focused builder tests, 141 API tests at 89.50% coverage, 31 frontend unit tests and 26 browser tests passed. Type checks, lint and production web build passed. No database schema changes, cloud deployment or remote branch changes.

Local commands require a trusted clone. Dashboard snapshots are manual. GitHub evidence checks are mocked and require Actions read permission and a cloudpilot-check.yml workflow. Repository rules are still needed outside CloudPilot. No claim of arbitrary code isolation, permanent routing, automatic push builds or verified external publishing.

Next task is to add authenticated runtime status synchronization binding the local pair to an owned project without exposing Docker to the API. Verify GitHub review and workflow read access in a disposable repository before any authorized live merge.

## Prior web review

See the [nine-page audit and delivery plan](development/web-audit.md). The rebuilt local web app passed 31 unit tests, 24 browser checks, TypeScript, lint and formatting checks. At 375 and 1440 pixels all nine routes loaded with HTTP 200, no horizontal document overflow and a visible Projects link. Hosted launch retry used fixtures. Live identity and publishing remain unverified.

Previous task was to add failing merge authorization tests in the API for absent, dismissed and stale approvals and failed or missing checks. Require evidence for the exact tested commit before calling GitHub merge. Do not merge PR #4.

## Previous hosting milestone

Ocean-Cup [PR #4](https://github.com/prashanth9894/Ocean-Cup/pull/4) remains open. Production remains on 7da8fd39. Develop 31238c5c passed the [push](https://github.com/prashanth9894/Ocean-Cup/actions/runs/51556147896) and [PR](https://github.com/prashanth9894/Ocean-Cup/actions/runs/51556154857) Docker build and HTTP comparisons after fixing the nginx startup race. Image repairs loaded 27 images at 390 and 1366 pixels. Confirm the team photo assignments during review.

The private Pages Worker at ocean-cup-develop-cloudpilot.pages.dev denied all five anonymous probes before and after signed access was enabled. API to Worker signing passed locally. The live signed-in path still needs verification. See [decision 3](architecture/decisions/0003-private-static-preview.md).

Passed 141 API tests (89.55% coverage), 31 web unit tests, 22 browser checks, two Worker tests, Ruff, mypy, ESLint, TypeScript and workflow syntax checks. All five Compose services healthy.

Next task is to open Ocean-Cup from the signed-in local Projects page and verify the hosted response commit and cookie expiry. Configure the GitHub production environment per [testing](development/testing.md) with PAGES_PROJECT set to ocean-cup-cloudpilot. Release is untested and inactive pending configuration, independent approval and merge. Leave main unchanged.

## Earlier evidence before private hosting

Ocean Cup [production](https://ocean-cup-cloudpilot.pages.dev/) serves main commit 7da8fd390fc04a1248e2c5937ee9044ad44b1a07 on Cloudflare Pages following explicit user approval. This was a one-time static upload. All 22 deployed files matched the SHA-256 manifest on recheck. Four image references in the source remain unresolved. The develop branch was not published or merged.

Projects, Activity, Team settings, Trash and Account share the workspace layout. Projects filter archived rows. Trash offers a permission-checked restore action. Existing GitHub projects expose their Dockerfile in Advanced build settings. The import wizard lets a static repository select Dockerfile mode. Chromium receives a file named Dockerfile without a .txt suffix. Page metadata is configured through PAGES_RELEASES and matched against both project ID and repository. The link is independent of local preview history.

The generated static image passed the operator build check against 22 files. Custom Dockerfiles still require an isolated builder. The app does not execute customer builds in the control plane. The full disposable API suite passed 136 tests at 90.48% coverage, including migration checks. A subsequent focused project run passed all seven tests including the new production link binding check. All 22 general browser checks passed, including the desktop and mobile Dockerfile download and keyboard navigation.

TypeScript, ESLint, Ruff and 31 web unit tests passed. The signed-in desktop and mobile runs passed folder or HTML preview, visitor denial, archive, keyboard restore, cancellation and rollback using disposable accounts. Desktop also checked worker recovery.

Next task is to verify the live GitHub App preview of develop and plan persistent developer-only hosting with access revocation. External hosting of develop requires separate approval. Keep the pull request unmerged. No automatic publishing is enabled.

## Historical verification before publishing

Ocean Cup follow-up on 2026-12-24 supersedes the earlier live verification plan. Created develop from 7da8fd3 and added only docs/preview-checklist.md in e29ff51. [PR #4](https://github.com/prashanth9894/Ocean-Cup/pull/4) opened via the GitHub connector. Main remains unchanged. No external deployment was requested.

Verified 22 files (7,876,610 bytes) through the preview handler with a temporary test cache at 1366 and 390 px. One stylesheet loaded, 21 of 25 images loaded, and neither viewport had horizontal overflow. Four referenced paths are absent from the archive. Ruff, mypy and 119 non-integration API tests passed after the change. The signed-in Chrome window stayed minimized and browser access was unavailable.

Next task is to verify Preview develop through CloudPilot's own signed-in GitHub App and resolve the four missing images with the repository owner's direction. Keep main unchanged.

### Previous milestone

Projects now opens on the dark searchable workspace. Choose a folder, drop a published directory, select one HTML file or import a GitHub repository. A static site needs index.html at its root. Local limits are 200 files, 2 MiB total and 15 minutes. GitHub automatic static selection excludes root package.json. Existing projects can use Preview develop. Branch creation, test confirmation and owner/admin merge are explicit actions. No live GitHub write or public release was performed.

Evidence from the rebuilt local stack includes 134 API tests with 90.74% coverage, migration and downgrade checks, 31 web unit tests, 20 general browser checks, two signed-in browser flows, TypeScript, ESLint, Ruff and mypy. All five default services reported healthy. Desktop selected a folder with nested CSS and JS. Mobile selected a single HTML file. A second browser without a grant received 403. Provider exchanges and GitHub writes used fixtures. Desktop visual review used a sample project. The list fit a 360px viewport. Dragging from the OS was not manually tested.

Next task is an authorized live develop preview and pull request on a disposable repository. Verify branch protection and merge separately. Remaining work includes immediate preview revocation, automated test evidence, isolated builds, public hosting and deployment after merge. Do not provision paid resources or publish without explicit approval.

## Earlier work

The selected test project completed its rehearsal according to the supplied screenshot. Read-only GitHub checks confirmed both index.html and style.css at the reviewed commit. The snapshot now reads up to four unique repository stylesheets at the same SHA. All five default services are healthy. Production build, TypeScript, ESLint, 30 web unit tests and 20 desktop/mobile Playwright checks passed. The browser tests used fixtures. The actual site was not visually verified in the user's session.

Next task is bounded, same-commit image previews with media validation and byte limits. Scripts and remote content remain disabled. Live hosting, customer code builds and AWS are still pending.

User screenshots show live GitHub authorization, repository listing and review of a main branch commit. Another screenshot showed a callback error alongside an existing connected account. The wizard now checks connection status before displaying a failure. Six focused wizard and project tests passed. Next, verify the selected project's import and rehearsal events. No live publication has been verified.

2026-12-21 configuration update supersedes the missing secret note below. Recreated the API after the operator updated the ignored environment file. GitHub authorization is enabled, App metadata resolved to cloudpilot-doc, the client ID check passed and CloudPilot uses `http://127.0.0.1:3100/api/auth/github/callback`. All five services are healthy. Projects returned HTTP 200 and web readiness confirmed PostgreSQL and Redis. Next task is interactive GitHub consent and a test repository import to verify the registered redirect and secret exchange. The builder remains disabled.

The final guided import browser checks passed on desktop (48.8s) and mobile (33.4s). Both used GitHub fixtures for search, keyboard selection, empty repositories and failed branch analysis. API tests verified rehearsal creation separately. Disposable Compose cleanup succeeded.

The local stack rebuilt successfully. All five services passed health checks and Celery completed scheduled empty batches. The API suite passed 111 tests at 92.31% coverage, including simulated promotion, cancellation, expiry and rollback. Alembic upgrade, drift check, downgrade and backfill passed on disposable PostgreSQL. Both PostgreSQL integration tests passed again after adding the interrupted transaction assertion. Ruff, strict mypy (29 files), web typecheck, ESLint, 25 Vitest tests, production build and 18 desktop/mobile Playwright checks passed.

The signed-in browser suite passed on desktop (33.3s) and mobile (35.1s) using the disposable provider fixture and real PostgreSQL, Redis and Celery. Both runs verified cancellation, successful event refresh, rollback and persistence after reload. Cleanup completed. Web typecheck, ESLint, production build and Python fixture lint, format and type checks passed. See [test instructions](development/testing.md).

Worker recovery passed on 2026-12-21. The desktop test (49.2s) killed the disposable worker after analysis began, verified stable history across the outage and restarted it. Both desktop and uninterrupted mobile (32.5s) verified the queue event and all seven following stages exactly once in order, plus cancellation and rollback. Cleanup, production web build, TypeScript, ESLint and spec formatting passed.

**Concurrency and build review, 2026-12-21.** Concurrent PostgreSQL sessions skipped locked releases and preserved the committed cancellation. 118 API tests passed with 92.65% coverage, including provider fixtures, workspace binding and migration checks. Ruff, formatting and strict mypy passed across the checked Python targets. Four mocked builder tests and a real two-build scratch OCI digest comparison passed. The optional image built and imported as UID 10002 without a Docker socket. No customer repository ran.

Web typecheck, lint, production build, 26 Vitest tests, 18 public browser tests and two signed-in desktop/mobile checks passed. The signed-in checks used a test identity provider and mocked GitHub responses. The public suite passed after scoping the recommender assertion to its own panel.

**Repository-first import, 2026-12-21.** Projects now opens a guided GitHub App import. The App metadata request succeeded and resolved the installation link. The local service reports GitHub user authorization disabled because the client secret is absent. No live customer repositories were accessed. The API suite passed 120 tests with 91.65% coverage on disposable PostgreSQL. Web unit tests passed 27 cases. Build, TypeScript, ESLint, Python type checks and formatting passed for the changed targets.

Next task is to complete the [operator setup](security/github-app.md) and verify the callback with the user's selected GitHub App test repository. Confirm account selection, access refresh, import, recorded commit and rehearsal events. The default stack supports rehearsals. Live deployment, customer build isolation, health probes, scan evidence, AWS and release approval remain open. See [local build evidence](architecture/decisions/local-build-evidence.md).

Read [AGENTS.md](../AGENTS.md), [README](../README.md), [PRD](requirements/PRD.md), [roadmap](roadmap.md) and [identity design](security/authentication.md). Inspect Git status and rerun `docker compose ps`. This is a new Windows monorepo initialized on main. No remote, deployment or production account is configured. The working tree is the source of truth.

**Phases 6–12 local verification · 2026-12-21** - `docker compose --profile test up --build --abort-on-container-exit tests` exited `0` against disposable PostgreSQL 16 and Redis 7.4: `alembic check` reported `No new upgrade operations detected.`, full upgrade/downgrade/backfill passed (`Existing user backfill and downgrade passed`), and **99/99** API tests passed (`22.27s`, **96.10%** statement coverage vs 85% gate), including `test_auth_flow.py` (10, incl. `test_installation_boundary`), `test_integration.py` (2), `test_auth_store.py` (2), `test_analyzer_unit.py` (13), `test_deployments_unit.py` (2), `test_github_catalog_contract.py` (8), `test_github_catalog_unit.py` (19), `test_github_installations_unit.py` (5), `test_github_webhook_unit.py` (13), `test_projects_unit.py` (6), `test_variables_unit.py` (3), `test_google.py` (9), `test_api.py` (6), and `test_migration_sql.py` (1). Local checks also passed: **Ruff** clean across `apps/api/cloudpilot`, `apps/api/tests`, and `apps/worker`; **strict mypy** clean across 22 source files; **15/15** web Vitest tests, **TypeScript typecheck**, and **ESLint (`--max-warnings=0`)** passed. No live provider calls or AWS provisioning were performed.

**Live Compose runtime verification · 2026-12-21** - `docker compose config --quiet` and `docker compose up -d --build --wait` succeeded (web production `next build` completed in `26.3s`; `api`, `db`, `redis`, `web`, and `worker` all reported `healthy`). `Invoke-RestMethod http://127.0.0.1:8100/ready` returned `status=ready, postgres=True, redis=True`. (`test-db` from the earlier test run remained healthy/running and can be stopped with `docker compose --profile test stop test-db`.)

**Web Projects UI & Compose wiring · 2026-12-21** - Wired optional `VARIABLE_KEY: ${VARIABLE_KEY:-}` (default empty, fail-closed `503`) into `compose.yaml`. Added allowlisted same-origin proxy `apps/web/src/app/api/v1/organizations/[...path]/route.ts`, typed Zod client `apps/web/src/lib/projects.ts`, `/projects` page (`apps/web/src/app/projects/page.tsx`), interactive `ProjectsManager` (projects CRUD/archive, environments, rehearsal deployments, cancel, verified-digest rollback, release event timeline, masked encrypted variables with confirmation modals), and nav link in `brand.tsx`. Verified locally: **19/19** web Vitest tests passed (8 test files, incl. `v1-proxy.test.ts` and `projects-manager.test.tsx`), **TypeScript typecheck** and **ESLint (`--max-warnings=0`)** passed. Backend previously passed **99/99** tests (**96.10%** coverage) in Docker Compose against PostgreSQL 16 + Redis 7.4.

**Phases 6–8 credential-ready GitHub App, auto-analysis & build policy · 2026-12-21** - Added real RS256 GitHub App adapter (`apps/api/cloudpilot/github_app.py`) with short-lived installation token exchange, read-only repo/branch listing, bounded manifest fetch (`package.json`, `requirements.txt`, `Dockerfile` only, max 32 KiB, path traversal blocked), and setup guide (`docs/security/github-app.md`). Wired `GITHUB_APP_ID` and `GITHUB_PRIVATE_KEY` (default empty, fail-closed `503`) into `compose.yaml` and `github_catalog.py`; added `POST /api/auth/catalog/{organization_id}/analyze` (repo snapshot → static analyzer) and `PUT /api/v1/organizations/{organization_id}/projects/{project_id}/repository` (project-repo binding inside `Project.config`, zero migration). Added Phase 8 isolated build policy & promotion gate (`apps/api/cloudpilot/builds.py`: `BuildRunner` protocol, Dockerfile static policy validator, immutable `sha256:` digest + scan gate, `POST .../builds/validate`). Added allowlisted web proxies and `GitHubPicker` component inside `/projects` (shows clear setup instructions when `503` — never fake repos). Verified locally: **91/91** non-integration API tests passed (14 deselected), **Ruff** clean across API/tests/worker, **strict mypy** clean across 24 source files, **21/21** web Vitest tests passed (9 test files). Note: live GitHub App credentials, Google OAuth credentials, isolated BuildKit execution, and AWS provisioning remain unconfigured/unverified until explicitly approved.

**Phases 6–8 Compose verification · 2026-12-21** - `docker compose --profile test up --build --abort-on-container-exit tests` exited `0` (`alembic check`: `No new upgrade operations detected.`, backfill/downgrade passed, **105/105** tests passed in `24.13s`, **94.33%** statement coverage). `docker compose up -d --build --wait` rebuilt and started `db`, `redis`, `worker`, `api`, and `web` all `healthy` (`migrate` exited `0`).

**Phases 11–12 Operations, Audit & Recommendations · 2026-12-21** - Added and mounted `apps/api/cloudpilot/operations.py` (`GET /summary`, `GET /notifications`, `GET /audit`, `POST /previews/cleanup`) and `apps/api/cloudpilot/recommendations.py` (`POST /api/v1/recommend` deterministic rules with workload tiers, utilization scaling, budget conflict detection, and assumptions — zero paid AI). Added edge-case coverage to `test_github_app_unit.py` (previously 79% in Compose coverage). Added authenticated `/operations` web page (`OperationsPanel`) and extended `/api/v1/organizations/[...path]` proxy allowlist. Verified locally: **94/94** non-integration API tests passed (14 deselected), **Ruff** clean across API/tests/worker, **22/22** web Vitest tests passed (10 test files).

**CI alignment, Recommender UI & E2E specs · 2026-12-21** - Added `/api/v1/recommend` same-origin proxy, `RecommenderPanel` on `/analyze`, `Check expired previews` button on `/operations`, `/operations` nav link in `Header`, `recommender-panel.test.tsx`, and Playwright E2E spec `apps/web/tests/e2e/analyze.spec.ts`. Formatted all Python (`ruff format`: **47/47** files clean) and web files (`prettier --check .`: **All matched files use Prettier code style!**) to match `.github/workflows/ci.yml`. Verified locally: **Ruff lint** clean, **TypeScript typecheck** clean, **ESLint (`--max-warnings=0`)** clean, **23/23** web Vitest tests passed (11 files).

**Netlify-style GitHub OAuth Wizard & Isolated Local Builder · 2026-12-21** - Added reversible migration `a1b2c3d4e5f6` (`github_connections` table storing AES-GCM encrypted GitHub OAuth tokens per org/user, never exposed to browsers). Added `apps/api/cloudpilot/github_oauth.py` (`GET /status`, `POST /start`, `GET /callback`, `DELETE /connection`, `GET /repos`, `GET /branches`, `GET /tree`, `GET /file`, `POST /auto-analyze`, `GET /download` capped at 25 MiB, `POST /deploy-local`). Added separate opt-in `builder` Compose profile (`apps/builder/builder.py`, `apps/builder/Dockerfile`) isolating Docker builds from `api` and `worker`. Added `DeployWizard` component inside `/projects` (1-click Connect GitHub → searchable repos → file tree & code preview → Download ZIP/Dockerfile → editable Dockerfile with policy check → Deploy locally with live loopback preview URL). Verified locally: **97/97** non-integration API tests passed (14 deselected), **Ruff** clean across API/tests/builder/worker. Note: live GitHub OAuth credentials, `BUILDER_TOKEN`, and the isolated `builder` Compose profile require local setup & user verification.

The previous live wizard verification plan is deferred pending isolated builder support.

The [account page](http://127.0.0.1:3100/account) has no real Google client configured. Complete the [provider checklist](security/authentication.md) when separately authorized. Live consent, token exchange, certificate retrieval and successful browser login have not been verified. Keep test doubles in tests only. See [ADR 0002](architecture/decisions/0002-identity.md).

## Delivery tracker

| Phase | Status | Evidence |
| --- | --- | --- |
| 0 Planning | Baseline recorded | BRD, PRD, SRS, stories, acceptance gates and cost limits in [requirements](requirements/PRD.md) and roadmap |
| 1 Architecture | Baseline recorded | Component, identity, deployment and ER diagrams, decision record, threat model and bootstrap migration |
| 2 Design | Local preview verified | Original SVG mark and illustration, light/dark tokens, responsive UI, sample workspace switcher, command dialog, chart and release filters. See [screenshots](development/design-system.md). |
| 3 Foundation | Local gates passed | Compose production images, health checks, SQLAlchemy, migrations, separate Celery process, tests, CI definition and [Windows instructions](development/windows.md) |
| 4 Identity | Implemented locally, real provider pending | Google OIDC adapter, browser-bound state, session expiry and revocation, profile and linked identity controls, audit, CSRF, Redis throttling and membership checks. |
| 5 Teams | Local implementation | [Workspaces](http://127.0.0.1:3100/workspaces) supports personal and shared organizations, in-app invitations, member roles and ownership transfer. |
| 6–15 | Pending | See [dependencies and acceptance criteria](roadmap.md). GitHub App integration next. |

## Decisions and environment

- Use a modular monolith and independently started API and worker. No user code executes here. No Docker socket, cloud credentials or paid infrastructure. Future builders must be isolated.
- Existing host services occupied 3000, 8000 and 5432. Use loopback 3100 for web and 8100 for API. Data services are private. Keep the generated local `.env` with its matching pgdata volume.
- The public dashboard uses static examples. Only the health panel is live. No GitHub integration, customer deployment engine, telemetry ingestion, secret manager, Terraform stack or billing exists.
- Host tools verified on Windows were Git 2.51.0, Node 22.19.0, npm 10.9.3, default Python 3.14.0, uv 0.13.10 with Python 3.12.16, Docker Engine 29.9.3 and Compose 5.7.1. No missing local runtime prerequisite.
- Locked web packages include Next.js 16.5.3, React 19.3.1, TypeScript 6.0.3, Tailwind 4.3.5, Lucide, Radix, TanStack Query, React Hook Form, Zod and Recharts. Shared UI and tests live under apps/web. ESLint 10 uses the Next plugin directly to avoid incompatible legacy plugin peer ranges.
- API runtime uses Python 3.12.16, FastAPI 0.168.3, Pydantic 2.14.4, SQLAlchemy 2.1.10, Alembic 1.20.1, psycopg 3.3.10 and Celery 5.7.0. Containers reported Node 22.24.0, PostgreSQL 16.16 and Redis 7.4.12. See `apps/api/uv.lock` and `apps/web/package-lock.json`.

## Phase 5 verification · 2026-12-21

- Development database at d4529a3d1101, with no detected drift. Disposable test-db passed full schema reversal and a seeded upgrade and downgrade that preserved the existing user. Test database stopped.
- 28 backend tests passed with 97.99% statement coverage. Twelve frontend tests and 14 Chromium checks passed. Ruff, mypy, TypeScript, ESLint, Prettier and the Compose production build passed. Five services healthy. PostgreSQL and Redis ready.
- Authenticated interactions were exercised through provider doubles and frontend fixtures. Desktop and mobile Chromium confirmed signed-out isolation. Live Google consent and a two-account browser walkthrough remain pending.
- In-app invitations require an existing user and expire after seven days. No emails are sent. The selector changes the management view only. Public deployment samples remain separate. Review invitation eligibility disclosure, concurrency under load and pagination before commercial rollout.

## Phase 4 verification · 2026-12-21

- Alembic head `5f1341bc7f82` adds identities, auth sessions, login challenges and audit events. Full upgrade, schema comparison, downgrade and re-upgrade passed on disposable PostgreSQL. The local development database is at head with no detected drift.
- 25 backend tests passed with 97.99% statement coverage. The test profile uses real PostgreSQL and Redis. Google exchange and ID token responses are simulated. Cross-user session access, all four organization roles, membership removal and foreign organization denial are covered.
- 10 Vitest checks and 12 Playwright checks passed, including account failure recovery and rejected anonymous edits. Authenticated UI behavior uses isolated component fixtures. Desktop and mobile Chromium tested the unconfigured account screen.
- TypeScript, ESLint, Prettier, Ruff, mypy, production build and locked dependency audits passed. API now uses google-auth 2.63.7, requests 2.34.2 and email-validator 2.4.0. Five runtime services healthy, test database stopped. Web readiness confirmed PostgreSQL and Redis.
- Gitleaks found no leaks in the offline 102-file snapshot. All 44 relative documentation links resolved. Final Alembic check detected no drift.
- Windows Git ownership differs between the sandbox-created .git directory and the interactive user. A command-scoped safe.directory setting worked for this project. No global Git settings changed. See [Windows troubleshooting](development/windows.md).
- Before production, verify Google login on an approved origin, establish per-client rate limits and retention, handle changes to provider email addresses, and apply resource-specific checks as features arrive.

## Foundation verification · 2026-12-21 (historical)

| Check | Result |
| --- | --- |
| Bootstrap and Compose | Config validated. Second setup kept .env. Production builds succeeded. Web, API, worker, db and redis healthy. Celery ping returned pong. Test database stopped after checks. |
| HTTP | 200 on web /, /dashboard, /docs, /api/ready and API /health, /ready, /docs. OpenAPI lists both probes. |
| Python | Ruff formatting and lint clean, strict mypy passed. Six unit tests and two integrations passed in Compose, 98.68% API statement coverage. |
| Schema | Upgrade → drift check → downgrade → upgrade passed on test-db. Development database at `05e9fc37eb76` with no detected drift. |
| Frontend | Type generation and strict type checking, ESLint, Prettier and six Vitest tests passed. |
| Browser | Six Chromium checks passed across desktop and mobile viewport emulation, including theme persistence, keyboard focus, navigation, sample filtering, live services and simulated API failure recovery. |
| Supply chain | npm audit and pip-audit on the locked Python runtime reported no known vulnerabilities at check time. |
| CI | Workflow passed local actionlint. Hosted GitHub Actions has not run. |
| Source and docs | Gitleaks reported no leaks on an offline snapshot of 82 Git-visible project files. All 37 relative Markdown links resolved. No Git history exists yet. |
| Restart | All five runtime containers stopped together with exit code 255 during a session interruption. The cause was not established. Running `docker compose up -d --wait` restored all five to healthy status. Web readiness and API liveness passed again. |

## Remaining limits

This preview is suitable for local development only. Do not publish the Compose network. Local PostgreSQL uses a bootstrap admin role and Redis relies on network isolation. Separate runtime privileges and production controls are pending. Browser coverage is Chromium only. Accessibility certification, physical-device testing, load tests, production security review and disaster recovery rehearsals remain open.

Cloud spend target is zero now. Later AWS testing targets INR 1,000 per month and approximately INR 4,000 overall. These are planning estimates. Explicit approval is required before any paid service, domain, infrastructure provisioning or external deployment.
