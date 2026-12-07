#!/bin/bash
# Ten-minute independent episode; does not change pilot/storm defaults.
set -Eeuo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -n "${PILOT_PYTHON:-}" ]]; then
  PYTHON_BIN="$PILOT_PYTHON"
elif [[ -n "${VIRTUAL_ENV:-}" && -x "$VIRTUAL_ENV/bin/python3" ]]; then
  PYTHON_BIN="$VIRTUAL_ENV/bin/python3"
elif [[ -x "$ROOT_DIR/.venv/bin/python3" ]]; then
  PYTHON_BIN="$ROOT_DIR/.venv/bin/python3"
else
  PYTHON_BIN="$(command -v python3)" || { echo '找不到python3。' >&2; exit 1; }
fi
cd "$ROOT_DIR"
if [[ $# -eq 0 ]]; then set -- plan; fi
if command -v caffeinate >/dev/null 2>&1; then
  exec caffeinate -i "$PYTHON_BIN" -u "$ROOT_DIR/crash10.py" "$@"
fi
exec "$PYTHON_BIN" -u "$ROOT_DIR/crash10.py" "$@"
