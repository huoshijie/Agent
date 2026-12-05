#!/bin/bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec python3 -u "$ROOT_DIR/episode.py" --episode "projects/穿越清朝当皇帝/episodes/ep001-pilot001" "$@"
