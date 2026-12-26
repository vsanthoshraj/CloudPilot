# CloudPilot Developer Guide

This guide covers how to set up, run, modify, migrate, and test CloudPilot locally.

---

## 1. Prerequisites

| Tool | Required Version / Notes |
| --- | --- |
| **Git** | Standard Git (on Windows, Git for Windows) |
| **Docker & Docker Compose** | Docker Engine with Linux containers and Compose v2 (`!override` support for rehearsal tests) |
| **Python + `uv`** | Python `3.12` (pinned in `apps/api/.python-version`), `uv` for local backend/builder tooling outside containers |
| **Node.js + `npm`** | Node `>=22.13` (matches CI and `apps/web/package.json`) |

> You do **not** need host PostgreSQL, Redis, AWS CLI, or Terraform to run or test CloudPilot locally.

---

## 2. Quick Start (Running the Stack)

### Step 1: Configure `.env`
- **Windows (PowerShell):**
  ```powershell
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
  ```
- **Linux / macOS (Bash):**
  Copy `.env.example` to `.env` and set a random `POSTGRES_PASSWORD`:
  ```bash
  cp .env.example .env
  sed -i "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" .env
  ```
  *(Optional integrations like `GOOGLE_CLIENT_ID`, `GITHUB_APP_ID`, `GITHUB_CLIENT_ID`, `VARIABLE_KEY`, and `BUILDER_TOKEN` can remain blank for a credential-free local preview.)*

### Step 2: Validate, Build, and Start
```bash
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps -a
```

### Step 3: Verify Readiness
- **API Liveness:** `http://127.0.0.1:8100/health`
- **API Readiness (PostgreSQL + Redis):** `http://127.0.0.1:8100/ready`
- **API Swagger Docs:** `http://127.0.0.1:8100/docs`
- **Web App:** `http://127.0.0.1:3100` (and `http://127.0.0.1:3100/api/ready`)
- **Celery Worker Ping:**
  ```bash
  docker compose exec -T worker celery -A worker:app inspect ping
  ```

### Stopping the Stack
```bash
docker compose --profile test down
```
Named volumes (`pgdata`, `redisdata`) are preserved. **Do not** run `docker compose down -v` unless you intend to wipe the local database (if `pgdata` already exists, `POSTGRES_PASSWORD` in `.env` must match the password used when the volume was created).

---

## 3. Day-to-Day Development Workflows

### Backend (`apps/api` & `apps/worker`)
1. Install/sync locked dependencies locally:
   ```bash
   cd apps/api
   uv sync --locked
   ```
2. After editing Python code in `apps/api/cloudpilot/` or `apps/worker/worker.py`, run static checks and unit tests:
   ```bash
   uv run --locked ruff check . ../worker
   uv run --locked ruff format --check . ../worker
   uv run --locked mypy
   uv run --locked python -m pytest -m "not integration"
   ```
3. Rebuild and restart the Compose runtime to test live changes:
   ```bash
   docker compose up -d --build --wait
   docker compose logs --tail 60 api worker migrate web
   ```

### Database Migrations (Alembic)
Never edit an already-applied migration. Always test migrations against the disposable `test-db` profile:
```bash
# Check current revision & schema drift
docker compose exec -T api alembic current
docker compose exec -T api alembic check

# Generate a new migration after editing apps/api/cloudpilot/models.py
docker compose run --rm --build tests alembic upgrade head
docker compose run --rm -v "${PWD}/apps/api/migrations:/srv/api/migrations" tests alembic revision --autogenerate -m "describe_change"
```
Inspect the generated SQL, constraint names, indexes, `upgrade()`, and `downgrade()` manually before committing.

### Frontend (`apps/web`)
For production parity, rebuild via `docker compose up -d --build --wait`.
For fast hot-reload UI development while keeping Compose `api`, `db`, `redis`, and `worker` running:
```bash
cd apps/web
npm ci
npm run dev -- --hostname 127.0.0.1 --port 3101
```
*(Set `API_ORIGIN=http://127.0.0.1:8100` if running Next.js outside Compose against the host-mapped API port.)*

Before committing web changes, run all frontend gates:
```bash
cd apps/web
npm run lint
npm run typecheck
npm run format:check
npm test
```

### Local Agent & Isolated Builder (`apps/builder`)
- **Builder unit tests:**
  ```bash
  cd apps/api
  uv run --locked python -m pytest -p no:cacheprovider ../builder
  ```
- **Opt-in OCI build smoke test** (requires local Docker default context):
  ```bash
  CP_TEST_OCI=1 uv run --locked python -m pytest -p no:cacheprovider ../builder
  ```
- **Running the Local Agent** (connects a trusted local Git repo to `/projects` -> **Local Docker**):
  - Windows: `.\scripts\agent.ps1 'C:\Projects\my-app' --allow-downloads --health /health`
  - Linux/macOS:
    ```bash
    cd apps/api
    uv run --locked python ../builder/agent.py /path/to/trusted-repo --allow-downloads --health /health
    ```

---

## 4. Full Test Matrix

### 1. Full Backend + Migration + Integration Suite (Disposable PostgreSQL & Redis)
Runs `alembic upgrade head`, `alembic check`, `alembic downgrade base`, `tests.verify_backfill`, `alembic upgrade head`, and `pytest --cov=cloudpilot --cov-fail-under=85`:
```bash
docker compose run --rm --build tests
docker compose --profile test stop test-db
```

### 2. Frontend Unit & Browser E2E Tests (Playwright Chromium)
Ensure the Compose `web` service is up and healthy on `127.0.0.1:3100`:
```bash
cd apps/web
npx playwright install chromium --only-shell
npm run e2e
```
Screenshots and failure traces are written to `apps/web/test-results/`.

### 3. Signed-In Deployment Rehearsal E2E (Windows PowerShell)
Spins up an isolated disposable Compose stack on port `3310`, tests Google OIDC fixture login, worker kill/recovery, cancellation, and rollback:
```powershell
.\scripts\test-rehearsals.ps1
```

### 4. Preview Worker & Supply Chain Checks
- **Cloudflare Preview Worker tests:**
  ```bash
  node --test infrastructure/preview/worker.test.mjs
  ```
- **Dependency audits:**
  - Frontend: `cd apps/web && npm audit --audit-level=high`
  - Backend:
    ```bash
    cd apps/api
    uv export --locked --no-dev --no-emit-project -o /tmp/cloudpilot-runtime.txt --quiet
    uvx pip-audit --require-hashes --disable-pip -r /tmp/cloudpilot-runtime.txt
    ```
- **Secret scan (Gitleaks):**
  ```bash
  docker run --rm --network none -v "${PWD}:/repo:ro" ghcr.io/gitleaks/gitleaks:v8.30.0 git --redact /repo
  ```

---

## 5. Contribution & Engineering Conventions

1. **Keep HTTP handlers thin:** Put business logic in typed services with explicit dependencies and scoped SQLAlchemy transactions.
2. **Enforce RBAC everywhere:** Every protected read and mutation must call `require_permission(...)`; add tests for denied (`401`/`403`) actions.
3. **Never touch applied migrations:** Add new Alembic revisions and test both `upgrade` and `downgrade` plus backfill.
4. **No secrets or live credentials in Git or tests:** Keep `.env` untracked, use test doubles in unit/E2E suites, and never point `tests` at persistent `db`.
5. **Update docs with changes:** Update `docs/PROJECT_STATUS.md` and `CHANGELOG.md` alongside feature/fix PRs, and verify relative Markdown links.
