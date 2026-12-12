#!/bin/bash
# Combined overnight generation tests. Default: background.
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
MODE=background
case "${1:-}" in
  '') ;;
  --foreground) MODE=foreground ;;
  --plan) MODE=plan ;;
  -h|--help)
    echo '用法：bash scripts/test-duration-limits.sh [--plan|--foreground]'
    echo '默认后台测试1080P、720P，各跑文生视频和q02图生视频。'
    echo '每组从15秒往下逐整数秒测试到3秒，首次成功进入下一组。'
    echo '--plan只显示计划；--foreground在当前终端运行。'
    exit 0 ;;
  *) echo "未知参数：$1" >&2; exit 2 ;;
esac
if [[ $# -gt 1 ]]; then echo '一次只接受一个选项。' >&2; exit 2; fi
cd "$ROOT_DIR"
for input in text_to_video.py h3_runner.py examples/text-to-video.txt \
  'projects/穿越清朝当皇帝/episodes/court001-60s/shots/q02/first-frame.png' \
  'projects/穿越清朝当皇帝/episodes/court001-60s/shots/q02/video-prompt.en.txt'; do
  if [[ ! -f "$input" ]]; then echo "缺少文件：$ROOT_DIR/$input" >&2; exit 1; fi
done
OUTPUT_ROOT_DIR="$("$PYTHON_BIN" - <<'PYROOT'
import h3_runner
print(h3_runner.load_settings()['output_root'])
PYROOT
)"
if [[ "$MODE" == plan ]]; then
  echo '计划：T2V/I2V × 1080P/720P，共4组，每组15秒→3秒。'
  echo '文生输入：examples/text-to-video.txt；图生输入：court001-60s/shots/q02。'
  echo '1080P测试画布1920x1088；720P测试画布1280x736；本次保存原片，不裁剪。'
  echo '每组首次成功后停止缩短时长；连接异常或服务忙碌时停止本批。'
  echo "结果父目录：$OUTPUT_ROOT_DIR"
  echo '仅预览，未启动生成或创建结果目录。'
  exit 0
fi
night_out="$OUTPUT_ROOT_DIR/night-test-$(date +%Y%m%d-%H%M%S)-$$-limits"
mkdir -p "$night_out"
cat > "$night_out/run.py" <<'PY'
import datetime
import hashlib
import json
import math
import re
import shutil
import sys
import time
import urllib.parse
from pathlib import Path

output = Path(sys.argv[1])
root = Path(sys.argv[2])
sys.path.insert(0, str(root))

import h3_runner as h
import text_to_video as t

targets = [('1080P', 1920, 1088), ('720P', 1280, 736)]
durations = list(range(15, 2, -1))
seed = 42
rows = []

def say(*args):
    print(datetime.datetime.now().strftime("[%m-%d %H:%M:%S]"),
          *args, flush=True)

def save_reports():
    h.write_report(output, rows)
    page = output / 'compare.html'
    content = page.read_text(encoding='utf-8')
    old = ('同批次使用同一首帧、提示词和种子。'
           '首个任务可能包含加载；不同尺寸和步数仍可能改变构图与动作。')
    content = content.replace(old,
        '本批测试1080P与720P的时长边界，分别使用文生视频和q02图生视频。'
        '每组从15秒往下逐整数秒测试到3秒，首次成功后停止该组。'
        '画布为1920×1088和1280×736，保存未经裁剪的原片；两种模式的提示词不同。')
    page.write_text(content, encoding='utf-8')
    lines = []
    for mode in ('T2V', 'I2V'):
        for tier, width, height in targets:
            group = [r for r in rows if r['mode'] == mode and r['tier'] == tier]
            winner = next((r for r in group if r['state'] == 'done'), None)
            if winner:
                line = ('%s %s：本轮最长成功请求%d秒，实际计划%.4f秒/%d帧；画布%dx%d' %
                    (mode,tier,winner['target_seconds'],winner['expected_seconds'],
                     winner['frames'],width,height))
                if winner['target_seconds'] == 15:
                    line += '（至少支持本次15秒请求，更长未测）'
            elif len(group) == len(durations) and all(r['state']=='failed' for r in group):
                line = '%s %s：3至15秒均未成功，查看具体错误。' % (mode,tier)
            else:
                line = '%s %s：尚未完成。' % (mode,tier)
            lines.append(line)
    (output/'summary.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    # Include mode/tier/target explicitly; the legacy CSV omits extra fields.
    import csv
    fields = ['mode','tier','target_seconds','expected_seconds','frames',
              'width','height','state','server_seconds','wall_seconds','job_id','file','error']
    with (output/'summary.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore')
        writer.writeheader();writer.writerows(rows)

def image_prompt(original, seconds, frames):
    prompt = re.sub(r'one continuous \d+(?:\.\d+)?-second shot',
                    'one continuous %.4f-second shot' % (frames/24),original,count=1)
    scale = seconds/8
    prompt = re.sub(r'From (\d+(?:\.\d+)?) to (\d+(?:\.\d+)?) seconds',
        lambda m:'From %.2f to %.2f seconds' % (float(m[1])*scale,float(m[2])*scale),prompt)
    prompt = re.sub(r'Sustain that endpoint naturally through \d+(?:\.\d+)? seconds',
                    'Sustain that endpoint naturally through %.4f seconds' % (frames/24),prompt)
    return prompt.replace('after the 8-second edit boundary',
                          'after the %d-second edit boundary' % seconds)

def main():
    txt = root / "examples/text-to-video.txt"
    shot = root / (
        "projects/穿越清朝当皇帝/episodes/court001-60s/shots/q02"
    )
    image = shot / "first-frame.png"
    prompt_file = shot / "video-prompt.en.txt"

    for path in (txt, image, prompt_file):
        if not path.is_file():
            raise RuntimeError("缺少输入文件：" + str(path))

    settings = h.load_settings()
    checker = h.Client(settings["port"], "", seed)
    status = checker.status()
    if status.get("generating") or status.get("queued", 0):
        raise RuntimeError("服务中还有任务，请等待完成再启动。")

    inputs = output / "inputs"
    inputs.mkdir()
    text_snapshot = inputs / "text-to-video.txt"
    image_snapshot = inputs / "q02-first-frame.png"
    shutil.copy2(txt, text_snapshot)
    shutil.copy2(image, image_snapshot)
    original = prompt_file.read_text(encoding="utf-8")
    (inputs / "q02-prompt.original.txt").write_text(
        original, encoding="utf-8"
    )
    image_hash = hashlib.sha256(image_snapshot.read_bytes()).hexdigest()

    save_reports()
    say("输出目录：", output)

    for mode in ("T2V", "I2V"):
        for tier, width, height in targets:
            say("开始分组：", mode, tier)
            for seconds in durations:
                frames = 5 + 17 * math.ceil((seconds * 24 - 5) / 17)
                name = "%s_%s_%ds_%dx%d" % (mode, tier, seconds, width, height)
                plan = t.make_plan(text_snapshot, seconds, "768p")
                if mode == "I2V":
                    plan["prompt"] = image_prompt(original, seconds, frames)
                    plan["input_text"] = original
                    plan["mode"] = "image-to-video"
                    plan["image_sha256"] = image_hash

                plan.update(
                    generation_width=width,
                    generation_height=height,
                    output_width=width,
                    output_height=height,
                    generation_frames=frames,
                    generation_seconds=frames / 24,
                    resolution="%dx%d" % (width, height),
                    seed=seed,
                    patch=h.PATCH,
                )
                h.json_write(output / (name + ".request.json"), plan)

                row = dict(
                    name=name, mode=mode, tier=tier, target_seconds=seconds,
                    width=width, height=height, frames=frames,
                    expected_seconds=round(frames / 24, 4),
                    steps=4, seed=seed, state="starting",
                    server_seconds="", wall_seconds="",
                    file="", job_id="", error="",
                    note="目标%d秒；原片约%.4f秒；未裁剪、未超分。"
                         % (seconds, frames / 24),
                )
                rows.append(row)
                started = time.monotonic()
                save_reports()

                say("测试：", name)
                client = h.Client(settings["port"], plan["prompt"], seed)

                try:
                    status = client.status()
                    if status.get("generating") or status.get("queued", 0):
                        raise RuntimeError("服务忙碌，停止本批，避免重复提交。")

                    row["state"] = "submitting"
                    save_reports()

                    # 每组尺寸只提交一次。
                    if mode == "T2V":
                        job = t.submit_text(client, plan, seed)
                    else:
                        job = client.submit(
                            dict(width=width, height=height,
                                 frames=frames, steps=4),
                            image_snapshot,
                        )

                    job_id = job.get("id")
                    if not isinstance(job_id, str) or not job_id:
                        raise RuntimeError("提交响应缺少有效任务ID。")

                    row["job_id"] = job_id
                    say("任务ID：", job_id)
                    save_reports()
                    previous = None

                    with (output / (name + ".events.jsonl")).open(
                        "w", encoding="utf-8"
                    ) as log:
                        while True:
                            state = job.get("state")
                            row["state"] = state
                            marker = (
                                state, job.get("step"), job.get("steps")
                            )
                            if marker != previous:
                                say(name, "状态：%s，采样：%s/%s" % marker)
                                log.write(
                                    json.dumps(job, ensure_ascii=False) + "\n"
                                )
                                log.flush()
                                save_reports()
                                previous = marker

                            if state in ("done", "failed"):
                                break
                            if state not in ("queued", "running"):
                                raise RuntimeError(
                                    "未知任务状态：" + str(state)
                                )

                            time.sleep(5)
                            job = client.api(
                                "/v1/generations/" +
                                urllib.parse.quote(job_id, safe="")
                            )

                    row["server_seconds"] = job.get("seconds")

                    if state == "failed":
                        row["error"] = str(job.get("error"))
                        say(name, "失败：", row["error"])
                    else:
                        row["state"] = "downloading"
                        video = output / (name + ".mp4")
                        client.download(job_id, video)
                        row.update(state="done", file=video.name)
                        say("成功保存：", video)

                except BaseException as exc:
                    row.update(
                        state="interrupted"
                        if isinstance(exc, KeyboardInterrupt)
                        else "client_error",
                        error=str(exc) or "客户端中断",
                    )
                    raise
                finally:
                    row["wall_seconds"] = round(
                        time.monotonic() - started, 2
                    )
                    save_reports()

                if row["state"] == "done":
                    say("本组最长成功请求：", mode, tier, seconds, "秒；实际计划", frames/24, "秒")
                    break

                time.sleep(1)

    say("全部测试结束")
    print((output / "summary.txt").read_text(encoding="utf-8"), flush=True)
    say("对比网页：", output / "compare.html")
    say("详细参数：", output / "summary.csv")

try:
    main()
except KeyboardInterrupt:
    say("客户端已停止；已提交的服务任务可能仍在运行。")
    sys.exit(130)
except Exception as exc:
    say("本批停止：", exc)
    say("请查看日志；不要立即重复提交未知状态的任务。")
    sys.exit(2)
PY
if [[ "$MODE" == foreground ]]; then
  echo "结果目录：$night_out"
  echo '当前终端运行，终端输出也保存到nohup.log。'
  caffeinate -i "$PYTHON_BIN" -u "$night_out/run.py" "$night_out" "$ROOT_DIR" 2>&1 | tee "$night_out/nohup.log"
else
  nohup caffeinate -i "$PYTHON_BIN" -u "$night_out/run.py" \
    "$night_out" "$ROOT_DIR" > "$night_out/nohup.log" 2>&1 < /dev/null &
  echo "后台客户端PID：$!"
  echo "结果目录：$night_out"
  echo "日志：$night_out/nohup.log"
  printf '查看进度：tail -f "%s/nohup.log"\n' "$night_out"
  echo '已启动后台客户端；实际生成状态以日志为准。请勿重复启动。'
fi
