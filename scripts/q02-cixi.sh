#!/bin/bash
set -Eeuo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ "${1:-}" == "--setup" ]]; then
  exec bash "$ROOT_DIR/scripts/q01-entry.sh" "$@"
fi
exec bash "$ROOT_DIR/scripts/q01-entry.sh" \
  --shot-dir "$ROOT_DIR/projects/穿越清朝当皇帝/episodes/court001-60s/shots/q02/cixi-3s" "$@"
