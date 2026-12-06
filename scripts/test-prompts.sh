#!/bin/bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -n "${PILOT_PYTHON:-}" ]]; then
  PYTHON_BIN="$PILOT_PYTHON"
elif [[ -n "${VIRTUAL_ENV:-}" && -x "$VIRTUAL_ENV/bin/python3" ]]; then
  PYTHON_BIN="$VIRTUAL_ENV/bin/python3"
elif [[ -x "$ROOT_DIR/.venv/bin/python3" ]]; then
  PYTHON_BIN="$ROOT_DIR/.venv/bin/python3"
else
  PYTHON_BIN="$(command -v python3)"
fi
if command -v caffeinate >/dev/null 2>&1; then
  exec caffeinate -i "$PYTHON_BIN" -u "$ROOT_DIR/prompt_lab.py" "$@"
fi
exec "$PYTHON_BIN" -u "$ROOT_DIR/prompt_lab.py" "$@"
