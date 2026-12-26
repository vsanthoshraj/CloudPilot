#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

# 1. Check required native runtimes (no Docker needed)
missing=()
for cmd in uv node npm psql redis-cli; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    missing+=("${cmd}")
  fi
done

if (( ${#missing[@]} > 0 )); then
  echo "Missing native dependencies: ${missing[*]}" >&2
  echo "" >&2
  echo "Install them on Ubuntu 24.04 with:" >&2
  echo "  sudo apt-get update && sudo apt-get install -y postgresql postgresql-contrib redis-server curl" >&2
  echo "  curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - && sudo apt-get install -y nodejs" >&2
  echo "  curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
  exit 1
fi

# 2. Ensure .env exists and load it
"${ROOT_DIR}/scripts/setup.sh"
set -a
# shellcheck disable=SC1091
source "${ROOT_DIR}/.env"
set +a

export POSTGRES_HOST="${POSTGRES_HOST:-127.0.0.1}"
export POSTGRES_PORT="${POSTGRES_PORT:-5432}"
export POSTGRES_DB="${POSTGRES_DB:-cloudpilot}"
export POSTGRES_USER="${POSTGRES_USER:-cloudpilot}"
export REDIS_URL="${REDIS_URL:-redis://127.0.0.1:6379/0}"
export WEB_PORT="${WEB_PORT:-3100}"
export API_PORT="${API_PORT:-8100}"
export API_ORIGIN="http://127.0.0.1:${API_PORT}"

# 3. Verify local PostgreSQL and Redis are reachable
if ! pg_isready -h "${POSTGRES_HOST}" -p "${POSTGRES_PORT}" >/dev/null 2>&1; then
  echo "PostgreSQL is not running on ${POSTGRES_HOST}:${POSTGRES_PORT}. Start it with: sudo systemctl start postgresql" >&2
  exit 1
fi

if ! redis-cli -u "${REDIS_URL}" ping >/dev/null 2>&1; then
  echo "Redis is not running at ${REDIS_URL}. Start it with: sudo systemctl start redis-server" >&2
  exit 1
fi

# 4. Sync Python deps & run Alembic migrations
echo "Syncing Python dependencies and running Alembic migrations..."
cd "${ROOT_DIR}/apps/api"
uv sync --locked
uv run --locked alembic upgrade head

# 5. Install & build Web UI (or use --dev for hot reload)
echo "Installing web dependencies..."
cd "${ROOT_DIR}/apps/web"
npm ci
if [[ "${1:-}" != "--dev" ]]; then
  npm run build
fi

# 6. Start API, Celery worker, and Web together with clean shutdown
pids=()
cleanup() {
  echo ""
  echo "Stopping native CloudPilot services..."
  for pid in "${pids[@]}"; do
    kill "${pid}" 2>/dev/null || true
  done
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

cd "${ROOT_DIR}/apps/api"
uv run --locked uvicorn cloudpilot.main:app --host 127.0.0.1 --port "${API_PORT}" &
pids+=($!)

PYTHONPATH="${ROOT_DIR}/apps/api" uv run --locked --project "${ROOT_DIR}/apps/api" \
  celery -A worker:app worker -B --schedule=/tmp/cloudpilot-beat --loglevel=INFO --concurrency=2 \
  --workdir "${ROOT_DIR}/apps/worker" &
pids+=($!)

cd "${ROOT_DIR}/apps/web"
if [[ "${1:-}" == "--dev" ]]; then
  npm run dev -- --hostname 127.0.0.1 --port "${WEB_PORT}" &
else
  npm run start -- --hostname 127.0.0.1 --port "${WEB_PORT}" &
fi
pids+=($!)

echo ""
echo "CloudPilot is starting natively (no Docker):"
echo "  Web: http://127.0.0.1:${WEB_PORT}"
echo "  API: http://127.0.0.1:${API_PORT}/docs"
echo "Press Ctrl+C to stop all services."

wait
