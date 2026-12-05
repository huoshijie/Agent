#!/bin/bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ "${1:-}" == "finish" ]]; then
  shift
  exec python3 -u "$ROOT_DIR/finish_pilot.py" "$@"
fi
exec python3 -u "$ROOT_DIR/episode.py" --episode "projects/穿越清朝当皇帝/episodes/ep001-pilot002" "$@"
