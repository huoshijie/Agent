#!/bin/bash
set -Eeuo pipefail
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
# Preserve caller cwd: relative TXT/output paths belong to the user, not the repository.
if command -v caffeinate >/dev/null 2>&1; then
  exec caffeinate -i "$PYTHON_BIN" -u "$ROOT_DIR/text_to_video.py" "$@"
fi
exec "$PYTHON_BIN" -u "$ROOT_DIR/text_to_video.py" "$@"
