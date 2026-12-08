#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${REPO_ROOT}/.venv"
STATE_DIR="${HOME}/.peb-explainer"

if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
  echo "[bootstrap] Creating .venv at ${VENV_DIR}"
  python3 -m venv "${VENV_DIR}"
fi

echo "[bootstrap] Installing pinned dependencies in editable mode..."
"${VENV_DIR}/bin/python" -m pip install -e "${REPO_ROOT}[dev]"

mkdir -p "${STATE_DIR}"

cd "${REPO_ROOT}"
"${VENV_DIR}/bin/python" -m ruff check .
"${VENV_DIR}/bin/python" -m mypy src tests scripts
"${VENV_DIR}/bin/python" -m pytest

echo "[bootstrap] Ready. State isolated at ${STATE_DIR}"
