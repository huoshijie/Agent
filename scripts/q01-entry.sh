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
if [[ "${1:-}" == "--setup" ]]; then
  if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
    echo "请先安装Node.js 22或更新版本（包含npm）。" >&2
    exit 1
  fi
  cd "$ROOT_DIR/video-renderer"
  npm ci --cache "$ROOT_DIR/video-renderer/.cache/npm" --no-audit --no-fund
  exec node render.mjs --check
fi
ENTRY="$ROOT_DIR/projects/穿越清朝当皇帝/episodes/court001-60s/shots/q01/entry-10s/run.py"
if command -v caffeinate >/dev/null 2>&1; then
  exec caffeinate -i "$PYTHON_BIN" -u "$ENTRY" "$@"
fi
exec "$PYTHON_BIN" -u "$ENTRY" "$@"
