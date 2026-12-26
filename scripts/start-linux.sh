#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: docker is not installed or not in PATH." >&2
  echo "Install Docker Engine / Docker Desktop and retry." >&2
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  echo "Error: Docker daemon is not running or current user lacks permission." >&2
  echo "Start the Docker service (sudo systemctl start docker) or add your user to the docker group." >&2
  exit 1
fi

"${ROOT_DIR}/scripts/setup.sh"

docker compose config --quiet
docker compose up -d --build --wait
docker compose ps

echo ""
echo "Checking API & Web readiness..."
curl --fail --silent http://127.0.0.1:8100/ready && echo ""
curl --fail --silent http://127.0.0.1:3100/api/ready && echo ""

echo ""
echo "CloudPilot is running:"
echo "  Web: http://127.0.0.1:3100"
echo "  API: http://127.0.0.1:8100/docs"
