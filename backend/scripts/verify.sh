#!/usr/bin/env bash
set -euo pipefail

# Run backend lint, unit tests, and dependency CVE scan.
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
if [ -n "${PYTHON_BIN:-}" ]; then
  :
elif [ -x "${BACKEND_DIR}/venv/bin/python" ]; then
  PYTHON_BIN="${BACKEND_DIR}/venv/bin/python"
else
  PYTHON_BIN="python3"
fi

cd "${BACKEND_DIR}"

if command -v ruff >/dev/null 2>&1; then
  ruff check app tests
elif [ -x "${BACKEND_DIR}/venv/bin/ruff" ]; then
  "${BACKEND_DIR}/venv/bin/ruff" check app tests
fi

PYTHONPATH="${BACKEND_DIR}" "${PYTHON_BIN}" -m unittest discover -s tests -v

if command -v pip-audit >/dev/null 2>&1; then
  pip-audit -r requirements.txt
elif [ -x "${BACKEND_DIR}/venv/bin/pip-audit" ]; then
  "${BACKEND_DIR}/venv/bin/pip-audit" -r requirements.txt
fi

