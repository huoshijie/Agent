#!/bin/bash
# Read-only viewer for the combined overnight T2V/I2V tests.
set -Eeuo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ACTION="summary"
REQUESTED_DIR=""
ACTION_SET=0
usage() {
  cat <<'HELP'
用法：bash scripts/night-results.sh [命令] [--dir "结果目录"]
  summary   显示测试结论（默认）
  compare   用浏览器打开视频对比页
  csv       打开CSV详细结果
  log       显示最近100行运行日志
  follow    实时跟踪日志，Ctrl+C只退出查看
  dir       打印结果目录
  folder    在访达打开结果目录
不指定--dir时，查找本机output_root下最近的night-test-*目录。
本脚本只查看已有结果，不启动或停止生成任务。
HELP
}
while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help|help) usage; exit 0 ;;
    --dir)
      if [[ $# -lt 2 || -z "$2" ]]; then echo '--dir后需要结果目录。' >&2; exit 2; fi
      REQUESTED_DIR="$2"; shift 2 ;;
    summary|compare|csv|log|follow|dir|folder)
      if [[ "$ACTION_SET" -eq 1 ]]; then echo '一次只指定一个命令。' >&2; exit 2; fi
      ACTION="$1"; ACTION_SET=1; shift ;;
    *) echo "未知参数：$1" >&2; usage; exit 2 ;;
  esac
done
if [[ -n "${PILOT_PYTHON:-}" ]]; then
  PYTHON_BIN="$PILOT_PYTHON"
elif [[ -n "${VIRTUAL_ENV:-}" && -x "$VIRTUAL_ENV/bin/python3" ]]; then
  PYTHON_BIN="$VIRTUAL_ENV/bin/python3"
elif [[ -x "$ROOT_DIR/.venv/bin/python3" ]]; then
  PYTHON_BIN="$ROOT_DIR/.venv/bin/python3"
else
  PYTHON_BIN="$(command -v python3)" || { echo '找不到python3。' >&2; exit 1; }
fi
RUN_DIR="$("$PYTHON_BIN" - "$ROOT_DIR" "$REQUESTED_DIR" <<'PY'
from pathlib import Path
import sys
try:
    repo = Path(sys.argv[1])
    if sys.argv[2]:
        folder = Path(sys.argv[2]).expanduser().resolve()
        if not folder.is_dir():
            raise ValueError('指定结果目录不存在：' + str(folder))
    else:
        sys.path.insert(0, str(repo))
        import h3_runner
        root = h3_runner.load_settings()['output_root']
        candidates = [p for p in root.glob('night-test-*') if p.is_dir()]
        if not candidates:
            raise ValueError('没有找到夜间测试目录：' + str(root / 'night-test-*') + '\n请在生成视频的Mac mini上查看，或用--dir指定结果目录。')
        # Existing overnight names begin with a fixed-width timestamp.
        folder = max(candidates, key=lambda p: p.name).resolve()
    print(folder)
except Exception as exc:
    print('错误：' + str(exc), file=sys.stderr)
    sys.exit(1)
PY
)"
if [[ "$ACTION" == dir ]]; then printf '%s\n' "$RUN_DIR"; exit 0; fi
echo "结果目录：$RUN_DIR"
case "$ACTION" in
  summary) TARGET="$RUN_DIR/summary.txt" ;;
  compare) TARGET="$RUN_DIR/compare.html" ;;
  csv) TARGET="$RUN_DIR/summary.csv" ;;
  log|follow) TARGET="$RUN_DIR/nohup.log" ;;
  folder) exec open "$RUN_DIR" ;;
esac
if [[ ! -f "$TARGET" ]]; then
  echo "文件尚未生成：$TARGET" >&2
  if [[ "$ACTION" == summary && -f "$RUN_DIR/nohup.log" ]]; then
    echo '先显示最近50行日志，以确认是否仍在运行或启动失败：' >&2
    tail -n 50 "$RUN_DIR/nohup.log"
  fi
  exit 1
fi
case "$ACTION" in
  summary) cat "$TARGET" ;;
  compare|csv) exec open "$TARGET" ;;
  log) tail -n 100 "$TARGET" ;;
  follow) exec tail -n 50 -f "$TARGET" ;;
esac
