# CloudPilot Project Workflow & Architecture

> **Status:** Development preview (`0.4.0`, unreleased). Local-first developer preview — **not production-ready**. Do not expose the local Docker Compose stack to the internet or run untrusted workloads.

CloudPilot is a self-service application deployment platform preview designed to simplify repository onboarding, configuration review, and release management for developers and small teams.

---

## 1. High-Level System Architecture

CloudPilot runs as a local-first Docker Compose monorepo composed of five default services (plus optional `test` and `builder` profiles) and an optional host-side **Local Agent**.

```mermaid
flowchart LR
    Browser["Browser<br/>(127.0.0.1:3100)"] -->|HTTP| Web["Next.js Web App<br/>(apps/web :3000)"]
    Browser -->|API / Docs| API["FastAPI Control Plane<br/>(apps/api :8000 -> :8100)"]
    Web -->|Same-origin proxy<br/>API_ORIGIN=http://api:8000| API
    API -->|SQLAlchemy / psycopg| DB[("PostgreSQL 16<br/>(db :5432)")]
    API -->|Auth rate-limits, health,<br/>local-agent state| Redis[("Redis 7.4<br/>(redis :6379)")]
    Migrate["Alembic One-Shot<br/>(alembic upgrade head)"] --> DB
    Worker["Celery Worker + Beat<br/>(apps/worker)"] -->|Broker & Beat| Redis
    Worker -->|Advance rehearsals| DB
    Agent["Host Local Agent<br/>(apps/builder/agent.py)"] -->|Outbound HTTPS/HTTP<br/>Bearer token poll| API
    Agent -->|Manages local containers| Docker["Host Docker Engine"]
```

### Services (`compose.yaml`)

| Service | Profile | Host Port | Role |
| --- | --- | --- | --- |
| `db` | default | none (private) | PostgreSQL 16 (`pgdata` volume) |
| `redis` | default | none (private) | Redis 7.4 Alpine (`redisdata` volume, AOF enabled) |
| `migrate` | default | none | Runs `alembic upgrade head` before `api` and `worker` start |
| `api` | default | `127.0.0.1:8100` | FastAPI control plane (`cloudpilot.main:app`) |
| `worker` | default | none | Celery worker + Beat (`worker:app`), polls every 3s for rehearsals |
| `web` | default | `127.0.0.1:3100` | Next.js 16 App Router UI (`apps/web`) |
| `test-db` | `test` | none | Disposable PostgreSQL 16 (`tmpfs`) |
| `tests` | `test` | none | Runs Alembic upgrade/check/downgrade, backfill check, and `pytest` (>=85% coverage) |
| `builder` | `builder` | `127.0.0.1:8090` | Opt-in isolated builder (`apps/builder/builder.py`, no host Docker socket by default) |

---

## 2. Repository Layout

| Path | Responsibility |
| --- | --- |
| `apps/api/cloudpilot/` | FastAPI routers, SQLAlchemy models, auth, GitHub adapters, analyzer, rehearsal engine, local runtime coordinator |
| `apps/api/migrations/` | Alembic migration environment and version history (`05e9fc37eb76` through `a1b2c3d4e5f6`) |
| `apps/api/tests/` | Unit and PostgreSQL/Redis integration tests |
| `apps/worker/worker.py` | Celery worker & Beat schedule (`cloudpilot.advance_rehearsals` every 3.0s) |
| `apps/builder/` | Isolated `builder.py` service, host `agent.py`, `pair.py` two-branch Docker runner, and `campus_profile.py` |
| `apps/web/src/app/` | Next.js App Router pages (`/`, `/dashboard`, `/projects`, `/workspaces`, `/operations`, `/analyze`, `/local`, `/account`, `/trash`, `/docs`) and same-origin API proxies (`/api/...`) |
| `apps/web/src/components/` | React UI panels, deploy wizard, projects manager, static preview, local runtime controls |
| `demos/` | Example local apps (`grad-showcase` / Orbit and `campus-seats`) |
| `infrastructure/` | `api.Dockerfile`, Cloudflare Pages preview `worker.mjs`, GitHub Actions check/release templates, Terraform boundary |
| `scripts/` | Windows PowerShell bootstrap (`setup.ps1`), `agent.ps1`, `pair.ps1`, `demo-pair.ps1`, `test-rehearsals.ps1`, `test-static-build.ps1` |
| `docs/` | BRD, PRD, SRS, architecture ADRs, security threat model, testing & development guides |

---

## 3. Core Data Model (`apps/api/cloudpilot/models.py`)

CloudPilot organizes state around multi-tenant **Organizations** (personal or shared) and **Projects**:

- **Identity & Sessions:** `User`, `Identity` (unique `(issuer, subject)`), `AuthSession` (hashed handle, `expires_at`, `revoked_at`), `LoginChallenge` (PKCE/state/nonce digests), `AuditEvent`.
- **Workspaces & RBAC:** `Organization` (with optional `personal_owner_id`), `Membership` (roles: `owner`, `admin`, `developer`, `viewer`), `Invitation` (7-day in-app invitations).
- **Projects & Releases:**
  - `Project` (scoped to `organization_id`, unique `slug`, `config` JSONB, `archived_at` soft-delete).
  - `Environment` (scoped to `project_id`, `kind` in `('production', 'preview')` — partial unique index enforces at most one `production` environment per project; `expires_at` for temporary previews).
  - `Deployment` (scoped to `environment_id`, idempotency `request_key`, `branch`, `commit_sha`, `image_digest`, `rehearsal` flag, `operation`, `source_id` for rollbacks).
  - `ReleaseEvent` (ordered timeline messages per deployment).
  - `Variable` (AES-GCM encrypted environment variables per environment, requires `VARIABLE_KEY`).
- **GitHub Integration:**
  - `Installation` (`github_installations`, one per org) & `Delivery` (`github_deliveries` for webhook idempotency).
  - `GitHubConnection` (`github_connections`, stores AES-GCM encrypted user OAuth tokens per `(organization_id, user_id)`).

---

## 4. End-to-End Workflows

### A. Authentication & Workspace Flow
1. **Credential-free mode:** By default, `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` are blank. Public pages (`/`, `/dashboard`, `/analyze`, `/docs`, `/local`) work with sample data and live `/ready` health checks.
2. **Google OIDC Sign-In (`apps/api/cloudpilot/auth/`):**
   - Browser initiates login via Next.js `/api/auth/[...path]` -> FastAPI `/api/auth/google/start`.
   - API creates a `LoginChallenge` (hashed state, PKCE verifier, nonce) and redirects to Google.
   - Callback validates state/nonce/ID token, upserts `User` + `Identity`, creates a personal `Organization` if missing, issues an `HttpOnly` session cookie (`AuthSession`), and records an `AuditEvent`.
3. **Workspaces (`/workspaces`):** Users can create shared organizations, invite existing registered users (in-app only, 7-day expiry), change roles (`owner`, `admin`, `developer`, `viewer`), or transfer ownership.

### B. Guided Project Onboarding & Static Analysis
From `/projects`, a signed-in user can either **Create empty project** or **Add new project**:
1. **GitHub App Catalog (`github_app.py` / `github_catalog.py`):** Uses RS256 App JWT + installation tokens to list repositories/branches and fetch bounded manifests (`package.json`, `requirements.txt`, `Dockerfile`, max 32 KiB, path traversal blocked).
2. **GitHub OAuth Wizard (`github_oauth.py`, `DeployWizard`):** 1-click user OAuth to browse repos, branches, file trees, preview files, download zipballs (capped at 25 MiB), and run `auto-analyze`.
3. **Static Analyzer (`analyzer.py`) & Recommender (`recommendations.py`):** Inspects repo manifests/files and produces deterministic framework/runtime detection and rule-based capacity recommendations (zero paid AI).
4. **Dockerfile Policy Gate (`builds.py`):** Validates Dockerfiles before building—blocks `docker.sock`, `--privileged`, `curl|sh`, `ADD http(s)://`, and embedded secrets; warns on `:latest`, root `USER`, or missing `EXPOSE`.

### C. Simulated Deployment Rehearsals (Default Compose Stack)
When a user triggers a deployment rehearsal from `/projects`:
1. `POST /api/v1/organizations/{org_id}/projects/{project_id}/environments/{env_id}/deployments` creates a `Deployment` row (`rehearsal=True`, `status='queued'`) and an initial `ReleaseEvent`.
2. Every **3 seconds**, Celery Beat (`apps/worker/worker.py`) runs `cloudpilot.advance_rehearsals` (`apps/api/cloudpilot/rehearsal.py`).
3. Using `SELECT ... FOR UPDATE SKIP LOCKED` (batch of 50), the worker advances each active rehearsal one stage at a time:
   ```
   queued -> analyzing -> building -> scanning -> pushing -> deploying -> verifying -> successful
   ```
4. Rollbacks validate `source_id` and `image_digest` against a prior successful rehearsal in the same environment and jump from `queued` to `deploying`.
5. On `successful`, it records `image_digest = "rehearsal:<id>"` (deliberately not a real OCI digest) and writes a `ReleaseEvent` at every transition. **No repository code is executed.**

### D. Static Site Preview & Private Hosting
- **Local Folder / HTML Preview (`sites.py`, `static_preview.tsx`):** Users can drop a local directory or HTML file (`index.html` at root, max 200 files, 2 MiB total, 15-minute expiry). Served on a project-scoped preview host with access grant cookies (`/_access`).
- **GitHub Commit HTML Preview (`stage_preview.py`):** In a GitHub rehearsal, **Preview HTML** renders `index.html` and up to 4 same-commit local stylesheets in a restricted sandbox (no JS execution).
- **Private Pages Worker (`infrastructure/preview/worker.mjs`):** Cloudflare Worker that verifies API-signed access grants before serving private `*.pages.dev` previews.

### E. Local Docker Agent & Two-Branch Pair Runner (`apps/builder/`)
For real Docker container execution on a **trusted local Git clone** (separate from web rehearsals):
1. **Pairing (`local_runtime.py` + `agent.py`):**
   - In `/projects` -> **Local Docker** -> **Connect computer**, the API issues a single-use pairing code (3-minute TTL) stored in Redis.
   - The operator runs `scripts\agent.ps1` (or `apps/builder/agent.py`) on their host, chooses a trusted Git repo with a committed `main` branch, and enters the code.
   - The agent exchanges the code for a 4-hour session-bound Bearer token (stored in agent memory; Redis holds hashed lookup, workspace/project/repo binding, heartbeat, 1 pending job, and last 10 outcomes).
2. **Polling & Execution:**
   - `agent.py` polls `/api/local-agent/` every 4 seconds.
   - Only fixed actions (`build`, `start`, `stop`, `restart`, `rollback`), validated branch names (`main`, `develop`), and 40-char commit SHAs are accepted.
   - `pair.py` builds/runs isolated containers (`cp-pair-...-main-...localhost:<port>` and `...-develop-...localhost:<port>`) with `--read-only`, `--cap-drop ALL`, `--no-new-privileges`, memory/PID limits, and `--network none` during builds (unless `--allow-downloads` is passed).
   - Supports `--campus` mode (`campus_profile.py`) for multi-container (`web`, `api`, `db`) `Campus Seats` stacks.

---

## 5. Security & Trust Boundaries

- **Control Plane vs. Execution:** `api` and `worker` have **no Docker socket** and never execute user code.
- **Same-Origin Web Proxy:** The browser talks only to Next.js (`127.0.0.1:3100`); Next.js proxies allowlisted paths to `http://api:8000` (`apps/web/src/app/api/v1/organizations/[...path]/route.ts`, `/api/auth/[...path]`, etc.).
- **Fail-Closed Secrets:** Missing `VARIABLE_KEY`, `GITHUB_APP_ID`/`GITHUB_PRIVATE_KEY`, `GOOGLE_CLIENT_ID`, or `BUILDER_TOKEN` disable those features cleanly (`503`) rather than falling back to insecure defaults.
- **Audit & Rate Limiting:** Auth and workspace mutations write to `audit_events`; Redis enforces auth rate limits.
