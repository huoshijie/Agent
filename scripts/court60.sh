#!/bin/bash
# Independent alternate-history court episode; reuse the existing H3 runner and native-audio editor.
set -Eeuo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EPISODE="projects/穿越清朝当皇帝/episodes/court001-60s"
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
usage() {
  cat <<'HELP'
用法：bash scripts/court60.sh [命令]
  check                     检查首帧、提示词、60秒计划和FFmpeg，不生成
  plan                      查看8个镜头的顺序和时长
  generate q01              只生成一个镜头（q01至q08）
  generate-all              顺序生成全部8镜，不拼接
  collect / select / assemble 沿用episode.py的对应命令与参数
  all [--skip-generation] [--dry-run]
                            检查→计划→生成8镜→收集→原声拼接60秒
all默认重新生成8镜；已有合格原片时用--skip-generation。
全流程不需要say，不接TTS，不加后期声音或未核对字幕。已有服务忙碌时不会自动杀任务。
HELP
}
check_inputs() {
  "$PYTHON_BIN" - "$EPISODE" "${1:-}" <<'PY'
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

if sys.version_info < (3, 9):
    raise SystemExit('需要Python 3.9或以上。')
import episode
folder, manifest = episode.load_episode(sys.argv[1])
records = json.loads((folder/'image-generation.json').read_text(encoding='utf-8'))['images']
expected = {row['shot']: row['sha256'] for row in records}
fields = ('integrated_multimodal_description:', 'overall_soundscape:', 'non_diegetic_music:')
if len(manifest['shots']) != 8 or sum(episode.edit_settings(s)['frames'] for s in manifest['shots']) != 1440:
    raise SystemExit('本版应为8镜、60秒（1440帧），请检查shots.json。')
for shot in manifest['shots']:
    image = episode.inside(folder, shot['image'])
    if not image.is_file() or image.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
        raise SystemExit('缺少有效PNG首帧：' + str(image))
    if episode.fingerprint(image) != expected.get(shot['name']):
        raise SystemExit('首帧哈希与image-generation.json不一致：' + shot['name'])
    prompt = episode.inside(folder, shot['prompt_file']).read_text(encoding='utf-8')
    positions = [prompt.find(field) for field in fields]
    if any(prompt.count(f) != 1 for f in fields) or positions != sorted(positions):
        raise SystemExit('H3三字段缺失、重复或顺序不对：' + shot['name'])
    if not prompt.startswith('For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.'):
        raise SystemExit('首帧指令不匹配I2VA格式：' + shot['name'])
ffmpeg = episode.ffmpeg_executable()
subprocess.run([ffmpeg, '-v', 'error', '-version'], check=True, stdout=subprocess.DEVNULL)
if sys.argv[2]:
    target = Path(sys.argv[2])
    target.mkdir(parents=True, exist_ok=False)
    shutil.copy2(folder/'shots.json', target/'shots.used.json')
    shutil.copy2(folder/'image-generation.json', target/'image-generation.used.json')
    shutil.copy2(folder/'sound/plan.json', target/'sound-plan.used.json')
    for shot in manifest['shots']:
        for key in ('image', 'prompt_file'):
            destination = target/shot[key]
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(episode.inside(folder, shot[key]), destination)
print('检查通过：8张首帧与哈希、H3提示词、60秒剪辑和FFmpeg；未启动H3。', flush=True)
print('FFmpeg：' + ffmpeg, flush=True)
PY
}
COMMAND="${1:-plan}"
if [[ $# -gt 0 ]]; then shift; fi
case "$COMMAND" in
  -h|--help|help) usage; exit 0 ;;
  check) if [[ $# -ne 0 ]]; then usage; exit 2; fi; check_inputs; exit 0 ;;
  plan|generate|generate-all|collect|select|assemble)
    if [[ "$COMMAND" == generate || "$COMMAND" == generate-all ]]; then check_inputs; fi
    if command -v caffeinate >/dev/null 2>&1; then
      exec caffeinate -i "$PYTHON_BIN" -u "$ROOT_DIR/episode.py" --episode "$EPISODE" "$COMMAND" "$@"
    fi
    exec "$PYTHON_BIN" -u "$ROOT_DIR/episode.py" --episode "$EPISODE" "$COMMAND" "$@" ;;
  all) ;;
  *) echo "未知命令：$COMMAND" >&2; usage; exit 2 ;;
esac
SKIP_GENERATION=0
DRY_RUN=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-generation) SKIP_GENERATION=1 ;;
    --dry-run) DRY_RUN=1 ;;
    *) echo "未知参数：$1" >&2; usage; exit 2 ;;
  esac
  shift
done
if [[ "$DRY_RUN" -eq 1 ]]; then
  echo '仅预览：实际运行将检查8张首帧、哈希、提示词、60秒计划和FFmpeg，并保存本次输入快照。'
  echo "$PYTHON_BIN -u episode.py --episode $EPISODE plan"
  if [[ "$SKIP_GENERATION" -eq 0 ]]; then echo "$PYTHON_BIN -u episode.py --episode $EPISODE generate-all"; fi
  echo "$PYTHON_BIN -u episode.py --episode $EPISODE collect"
  echo "$PYTHON_BIN -u episode.py --episode $EPISODE assemble"
  exit 0
fi
WORKFLOW_ROOT="$("$PYTHON_BIN" - "$EPISODE" <<'PY'
import sys
import episode
import h3_runner
print(episode.local_dir(h3_runner.load_settings(), h3_runner.resolve_path(sys.argv[1]))/'workflows')
PY
)"
RUN_DIR="$WORKFLOW_ROOT/$(date '+%Y%m%d-%H%M%S')-$$"
mkdir -p "$RUN_DIR"
LOG_FILE="$RUN_DIR/workflow.log"
workflow() {
  STAGE='检查与输入快照'
  write_status() {
    printf 'state=%s\nstage=%s\npid=%s\nupdated=%s\nlog=%s\n' \
      "$1" "$STAGE" "$$" "$(date '+%Y-%m-%d %H:%M:%S %z')" "$LOG_FILE" > "$RUN_DIR/status.txt"
  }
  on_exit() {
    local code=$?
    trap - EXIT
    if [[ "$code" -eq 0 ]]; then
      write_status done || true
      echo '60秒原声拼接完成，rough-cut.mp4实际路径见上方；效果仍需人工看听。'
    else
      write_status failed || true
      echo "流程停止：${STAGE}，退出码${code}。已提交的服务任务可能仍在运行。"
    fi
    echo "完整日志：$LOG_FILE"
    exit "$code"
  }
  trap on_exit EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  write_status running
  echo "代码目录：$ROOT_DIR"
  echo "Python：$PYTHON_BIN"
  echo "本版：$EPISODE"
  echo "流程日志：$LOG_FILE"
  if command -v caffeinate >/dev/null 2>&1; then caffeinate -i -w "$$" >/dev/null 2>&1 & fi
  check_inputs "$RUN_DIR/inputs"
  run_step() {
    STAGE="$1"; shift
    write_status running
    echo "[$(date '+%F %T')] $STAGE"
    "$PYTHON_BIN" -u "$ROOT_DIR/episode.py" --episode "$EPISODE" "$@"
  }
  run_step '查看60秒计划' plan
  if [[ "$SKIP_GENERATION" -eq 0 ]]; then run_step '依次生成8个镜头' generate-all; fi
  run_step '收集当前匹配原片' collect
  run_step '保留原声拼接60秒' assemble
  exit 0
}
workflow 2>&1 | tee -a "$LOG_FILE"
