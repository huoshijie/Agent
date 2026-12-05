#!/bin/bash
# Run from any directory; compatible with the Bash 3.2 bundled with macOS.
set -Eeuo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EPISODE="projects/穿越清朝当皇帝/episodes/ep001-pilot002"
SKIP_GENERATION=0
DRY_RUN=0
RATE=160
VOICE=""

usage() {
  cat <<'HELP'
用法：bash scripts/pilot-all.sh [选项]
默认顺序：计划 → 生成六段 → 收集 → 保留原声拼接 → 原声字幕版 → 中文旁白字幕版
  --skip-generation  使用已经生成的当前版本视频，从收集开始，不重新生成
  --rate N           系统中文旁白语速，默认160（80–300）
  --voice NAME       指定本机完整普通话声音名；含空格时加引号
  --dry-run          仅显示将执行的命令，不创建目录、不生成、不合成
  -h, --help         查看说明
Python优先顺序：PILOT_PYTHON指定值 → 当前虚拟环境 → 仓库.venv → PATH中的python3。
首次启动前应已安装requirements.txt及普通话声音。失败即停；不会自动重试生成。
HELP
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-generation) SKIP_GENERATION=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --rate|--voice)
      if [[ $# -lt 2 ]]; then echo "缺少参数：$1" >&2; exit 2; fi
      if [[ "$1" == "--rate" ]]; then RATE="$2"; else VOICE="$2"; fi
      shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数：$1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ -n "${PILOT_PYTHON:-}" ]]; then
  PYTHON_BIN="$PILOT_PYTHON"
elif [[ -n "${VIRTUAL_ENV:-}" && -x "$VIRTUAL_ENV/bin/python3" ]]; then
  PYTHON_BIN="$VIRTUAL_ENV/bin/python3"
elif [[ -x "$ROOT_DIR/.venv/bin/python3" ]]; then
  PYTHON_BIN="$ROOT_DIR/.venv/bin/python3"
else
  PYTHON_BIN="$(command -v python3)" || { echo "找不到python3。" >&2; exit 1; }
fi
FINISH_ARGS=(--rate "$RATE")
if [[ -n "$VOICE" ]]; then FINISH_ARGS+=(--voice "$VOICE"); fi
cd "$ROOT_DIR"

show_command() {
  "$PYTHON_BIN" -c 'import shlex, sys; print("  " + shlex.join(sys.argv[1:]))' "$@"
}
if [[ "$DRY_RUN" -eq 1 ]]; then
  show_command "$PYTHON_BIN" -u "$ROOT_DIR/episode.py" --episode "$EPISODE" plan
  if [[ "$SKIP_GENERATION" -eq 0 ]]; then
    show_command "$PYTHON_BIN" -u "$ROOT_DIR/episode.py" --episode "$EPISODE" generate-all
  fi
  show_command "$PYTHON_BIN" -u "$ROOT_DIR/episode.py" --episode "$EPISODE" collect
  show_command "$PYTHON_BIN" -u "$ROOT_DIR/episode.py" --episode "$EPISODE" assemble
  show_command "$PYTHON_BIN" -u "$ROOT_DIR/finish_pilot.py" --no-narration
  show_command "$PYTHON_BIN" -u "$ROOT_DIR/finish_pilot.py" "${FINISH_ARGS[@]}"
  exit 0
fi

# Resolve the same output root used by the generation and editing commands.
WORKFLOW_ROOT="$("$PYTHON_BIN" - <<'PY'
import episode
import h3_runner
folder = h3_runner.resolve_path(episode.DEFAULT_EPISODE)
print(episode.local_dir(h3_runner.load_settings(), folder) / 'workflows')
PY
)"
RUN_DIR="$WORKFLOW_ROOT/$(date '+%Y%m%d-%H%M%S')-$$"
mkdir -p "$RUN_DIR"
LOG_FILE="$RUN_DIR/workflow.log"

workflow() {
STAGE="检查环境"

write_status() {
  printf 'state=%s\nstage=%s\npid=%s\nupdated=%s\nlog=%s\n' \
    "$1" "$STAGE" "$$" "$(date '+%Y-%m-%d %H:%M:%S %z')" "$LOG_FILE" > "$RUN_DIR/status.txt"
}
on_exit() {
  local code=$?
  trap - EXIT
  if [[ "$code" -eq 0 ]]; then
    write_status done || true
    echo "[$(date '+%F %T')] 全流程完成；两个版本的sample.mp4路径见上方。"
  else
    write_status failed || true
    echo "[$(date '+%F %T')] 流程停止：${STAGE}，退出码${code}；后续步骤未执行。"
    echo "已经提交给mmh3的任务可能仍在运行；先用bash scripts/status.sh查看。"
  fi
  echo "完整日志：$LOG_FILE"
  exit "$code"
}
trap on_exit EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
write_status running
echo "[$(date '+%F %T')] 开始新版pilot002全流程"
echo "代码目录：$ROOT_DIR"
echo "Python：$PYTHON_BIN"
echo "本次运行目录：$RUN_DIR"
echo "完整日志：$LOG_FILE"

# Keep the whole pipeline awake, including editing after H3 has finished.
# The assertion ends automatically when this shell exits.
if command -v caffeinate >/dev/null 2>&1; then
  caffeinate -i -w "$$" >/dev/null 2>&1 &
fi

# Fail before lengthy generation if editing dependencies or the voice are missing.
PILOT_RATE="$RATE" PILOT_VOICE="$VOICE" "$PYTHON_BIN" - <<'PY'
import os
import sys
import subprocess
if sys.version_info < (3, 9):
    raise SystemExit('需要Python 3.9或以上。')
import episode
import finish_pilot
rate = int(os.environ['PILOT_RATE'])
if not 80 <= rate <= 300:
    raise SystemExit('--rate应在80到300之间。')
ffmpeg = episode.ffmpeg_executable()
subprocess.run([ffmpeg, '-v', 'error', '-version'], check=True, stdout=subprocess.DEVNULL)
voice = finish_pilot.choose_voice(os.environ['PILOT_VOICE'] or None, finish_pilot.chinese_voices())
print('FFmpeg：' + ffmpeg, flush=True)
print('普通话声音：' + voice + '；语速：' + str(rate), flush=True)
PY

run_step() {
  STAGE="$1"; shift
  write_status running
  echo
  echo "[$(date '+%F %T')] $STAGE"
  show_command "$@"
  "$@"
}

run_step "查看新版计划" "$PYTHON_BIN" -u "$ROOT_DIR/episode.py" --episode "$EPISODE" plan
if [[ "$SKIP_GENERATION" -eq 0 ]]; then
  run_step "依次生成六个镜头" "$PYTHON_BIN" -u "$ROOT_DIR/episode.py" --episode "$EPISODE" generate-all
else
  echo "跳过生成，使用当前图片、提示词和参数对应的已有成功视频。"
fi
run_step "收集最新成功版本（仍需人工看片）" "$PYTHON_BIN" -u "$ROOT_DIR/episode.py" --episode "$EPISODE" collect
run_step "拼接并保留H3原声" "$PYTHON_BIN" -u "$ROOT_DIR/episode.py" --episode "$EPISODE" assemble
run_step "制作原声音效＋字幕版" "$PYTHON_BIN" -u "$ROOT_DIR/finish_pilot.py" --no-narration
run_step "制作原声＋中文旁白＋字幕版" "$PYTHON_BIN" -u "$ROOT_DIR/finish_pilot.py" "${FINISH_ARGS[@]}"
exit 0
}

# pipefail retains the workflow's failure code while tee writes both log destinations.
workflow 2>&1 | tee -a "$LOG_FILE"
