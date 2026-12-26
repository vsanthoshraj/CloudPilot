#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"
TEMPLATE_FILE="${ROOT_DIR}/.env.example"

if [[ -f "${ENV_FILE}" ]]; then
  echo "Kept existing .env"
  exit 0
fi

if [[ ! -f "${TEMPLATE_FILE}" ]]; then
  echo "Missing ${TEMPLATE_FILE}" >&2
  exit 1
fi

if command -v openssl >/dev/null 2>&1; then
  PASSWORD="$(openssl rand -hex 32)"
else
  PASSWORD="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
fi

python3 - "${TEMPLATE_FILE}" "${ENV_FILE}" "${PASSWORD}" <<'PY'
import pathlib, sys
template_path, env_path, password = sys.argv[1:4]
text = pathlib.Path(template_path).read_text(encoding="utf-8")
updated = text.replace("POSTGRES_PASSWORD=", f"POSTGRES_PASSWORD={password}", 1)
pathlib.Path(env_path).write_text(updated, encoding="utf-8")
PY

echo "Created local .env"
