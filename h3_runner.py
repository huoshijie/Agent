#!/usr/bin/env python3
"""Local mmh3 comparison runner. Python standard library only; no pip install.

API contract: https://github.com/mmh3-org/mmh3/blob/master/docs/server.md
"""
import argparse
import csv
import datetime
import html
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid


PATCH = "minimax_h3_fasth3_vsa_datafree_patch_rank64.safetensors"
MODEL_FILES = [
    "diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors",
    "text_encoders/qwen3vl_32b_minimax_h3_int8_convrot.safetensors",
    "vae/minimax_h3_audio_vae_fp32.safetensors",
    "vae/minimax_h3_video_vae_int8_convrot.safetensors",
    "patches/" + PATCH,
]



def json_write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


class Client:
    def __init__(self, port, prompt, seed):
        self.prompt = prompt
        self.seed = seed
        self.base = "http://127.0.0.1:%d" % port
        # Local API requests must never pass through the user's internet proxy.
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def api(self, path, data=None, content_type=None):
        headers = {"Content-Type": content_type} if content_type else {}
        request = urllib.request.Request(self.base + path, data=data, headers=headers)
        try:
            with self.opener.open(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            detail = exc.read(8192).decode("utf-8", errors="replace")
            raise RuntimeError("HTTP %s: %s" % (exc.code, detail)) from exc

    def status(self):
        status = self.api("/v1/status")
        if not isinstance(status, dict) or not all(key in status for key in ("models", "generations", "queued")):
            raise RuntimeError("端口返回的不是预期的 mmh3 状态接口。")
        return status

    def submit(self, case, image):
        boundary = "mmh3-" + uuid.uuid4().hex
        parts = []
        fields = {"prompt": self.prompt, "patch": PATCH, "seed": str(self.seed)}
        fields.update({key: str(case[key]) for key in ("width", "height", "frames", "steps")})
        for key, value in fields.items():
            parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, key, value)).encode("utf-8"))
        mime = "image/png" if image.suffix.lower() == ".png" else "image/jpeg"
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"first-frame\"; filename=\"first-frame%s\"\r\nContent-Type: %s\r\n\r\n" % (boundary, image.suffix.lower(), mime)).encode("ascii"))
        parts.append(image.read_bytes())
        parts.append(("\r\n--%s--\r\n" % boundary).encode("ascii"))
        return self.api("/v1/generations", b"".join(parts), "multipart/form-data; boundary=" + boundary)

    def download(self, job_id, path):
        temporary = path.with_suffix(".mp4.incomplete")
        url = self.base + "/v1/generations/" + urllib.parse.quote(job_id, safe="") + "/video"
        with self.opener.open(url, timeout=120) as response:
            if "video/mp4" not in response.headers.get("Content-Type", "").lower():
                raise RuntimeError("服务器返回的不是MP4视频，已停止保存。")
            with temporary.open("wb") as destination:
                shutil.copyfileobj(response, destination)
        if temporary.stat().st_size == 0:
            raise RuntimeError("下载得到的视频为空。")
        temporary.replace(path)


def ensure_server(client, project, runtime):
    try:
        status = client.status()
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        status = None
    if status is not None:
        print("复用已有本地 mmh3 服务：" + client.base, flush=True)
        print("请确认该服务使用相同的模型目录。", flush=True)
        return status
    runtime.mkdir(parents=True, exist_ok=True)
    binary = project / "target/release/mmh3"
    command = ["caffeinate", "-i", str(binary), "server", "--models", str(project / "models"), "--listen", "127.0.0.1:" + client.base.rsplit(":", 1)[1], "--jobs", str(runtime / "jobs")]
    log_path = runtime / "server.log"
    with log_path.open("ab", buffering=0) as log:
        process = subprocess.Popen(command, cwd=str(project), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    json_write(runtime / "process.json", {"pid": process.pid, "command": command})
    print("正在启动本地常驻服务；日志：" + str(log_path), flush=True)
    for _ in range(60):
        if process.poll() is not None:
            raise RuntimeError("常驻服务启动失败。查看 %s 的最后几行；请确认 make build 包含 metal,server。" % log_path)
        try:
            return client.status()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            time.sleep(1)
    raise RuntimeError("服务60秒内没有就绪，请检查 %s。服务进程可能仍在运行。" % log_path)


def stop_server(runtime):
    record = runtime / "process.json"
    if not record.exists():
        print("没有找到本脚本启动的服务记录；不会停止其他服务。")
        return
    state = json.loads(record.read_text(encoding="utf-8"))
    pid = int(state["pid"])
    if pid <= 1:
        raise RuntimeError("服务PID记录无效。")
    result = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True)
    command = result.stdout.strip()
    if not command:
        record.unlink()
        print("服务已经退出。")
        return
    if str(runtime / "jobs") not in command or "mmh3" not in command or "server" not in command:
        raise RuntimeError("PID已不对应本脚本的服务，为避免误停，未发送停止信号。")
    if os.getpgid(pid) != pid:
        raise RuntimeError("服务进程组不符合记录，未停止进程。")
    os.killpg(pid, signal.SIGTERM)
    print("已请求停止本脚本的服务，当前生成也会中止。")
    # Keep the record until the process is confirmed gone, so a second stop can still find it.


def write_report(run_dir, rows):
    columns = ["name", "width", "height", "frames", "expected_seconds", "steps", "seed", "state", "server_seconds", "wall_seconds", "file", "job_id", "note", "error"]
    with (run_dir / "summary.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    json_write(run_dir / "results.json", rows)
    cards = []
    for row in rows:
        escape = lambda value: html.escape(str(value), quote=True)
        title = "%s — %s×%s，约%s秒，%s步" % (row["name"], row["width"], row["height"], row["expected_seconds"], row["steps"])
        video = '<video controls preload="metadata" src="%s"></video>' % escape(row["file"]) if row.get("file") else "<p>尚无可播放文件</p>"
        cards.append("<article><h2>%s</h2>%s<p>%s</p><p>状态：%s；服务耗时：%s秒；端到端：%s秒</p><p>%s</p></article>" % (escape(title), video, escape(row["note"]), escape(row["state"]), escape(row.get("server_seconds", "")), escape(row.get("wall_seconds", "")), escape(row.get("error", ""))))
    page = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>《穿越清朝当皇帝》时长与镜头对比</title>
<style>body{font:16px system-ui;margin:24px;background:#f3f4f6;color:#202124}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:20px}article{background:white;padding:16px;border-radius:12px}h2{font-size:18px}video{width:100%;background:#111}p{line-height:1.6;overflow-wrap:anywhere}</style>
<h1>《穿越清朝当皇帝》时长与镜头对比</h1><p>同批次使用同一首帧、提示词和种子。首个任务可能包含加载；不同尺寸和步数仍可能改变构图与动作。预计时长按24 FPS计算，实际以文件为准。高分辨率不等于画质一定更好。刷新此页查看最新结果。</p><main>""" + "".join(cards) + "</main></html>"
    (run_dir / "compare.html").write_text(page, encoding="utf-8")


def run_comparison(client, image, run_dir, cases, seed, prompt):
    rows = []
    for index, case in enumerate(cases, 1):
        stem = "%s_%dx%d_%df_%dsteps" % (case["name"], case["width"], case["height"], case["frames"], case["steps"])
        row = dict(case, expected_seconds=round(case["frames"] / 24, 2), seed=seed, state="submitting", server_seconds="", wall_seconds="", file="", job_id="", error="")
        rows.append(row)
        write_report(run_dir, rows)
        print("\n[%d/%d] %s，约%s秒，%d步" % (index, len(cases), stem, row["expected_seconds"], case["steps"]), flush=True)
        start = time.monotonic()
        try:
            job = client.submit(case, image)
            job_id = job.get("id")
            if not isinstance(job_id, str) or not job_id:
                raise RuntimeError("提交响应没有有效任务ID。")
            row["job_id"] = job_id
            json_write(run_dir / (stem + ".request.json"), dict(row, prompt=prompt, first_frame=str(image), patch=PATCH))
            previous = None
            with (run_dir / (stem + ".events.jsonl")).open("w", encoding="utf-8") as log:
                while True:
                    state = job.get("state")
                    if state not in ("queued", "running", "done", "failed"):
                        raise RuntimeError("未知任务状态：%r" % state)
                    row["state"] = state
                    marker = (state, job.get("step"), job.get("steps"))
                    if marker != previous:
                        print("  状态：%s，采样：%s/%s" % marker, flush=True)
                        log.write(json.dumps(job, ensure_ascii=False) + "\n")
                        log.flush()
                        previous = marker
                    if state in ("done", "failed"):
                        break
                    time.sleep(2)
                    job = client.api("/v1/generations/" + urllib.parse.quote(job_id, safe=""))
            row["server_seconds"] = job.get("seconds")
            if state == "failed":
                row["error"] = str(job.get("error") or "服务器报告生成失败")
                print("  这段失败：" + row["error"] + "；继续下一段。", flush=True)
            else:
                target = run_dir / (stem + ".mp4")
                try:
                    client.download(job_id, target)
                    row["file"] = target.name
                    print("  已保存：" + str(target), flush=True)
                except Exception as exc:
                    row["state"] = "download_failed"
                    row["error"] = str(exc)
                    print("  生成已完成，但获取文件失败：" + str(exc), flush=True)
        except BaseException as exc:
            row["state"] = "client_interrupted" if isinstance(exc, KeyboardInterrupt) else "client_error"
            row["error"] = str(exc) or "用户中止客户端；服务中的任务可能仍在运行"
            # Never resubmit a POST automatically: an accepted job may be running already.
            raise
        finally:
            row["wall_seconds"] = round(time.monotonic() - start, 2)
            write_report(run_dir, rows)
    return rows


ROOT = Path(__file__).resolve().parent


def resolve_path(value):
    path = Path(value).expanduser()
    return (path if path.is_absolute() else ROOT / path).resolve()


def load_settings(config_path=None):
    path = resolve_path(config_path) if config_path else ROOT / "config.local.json"
    if not config_path and not path.exists():
        path = ROOT / "config.example.json"
    values = json.loads(path.read_text(encoding="utf-8"))
    for key, environment in (("mmh3_dir", "MMH3_DIR"), ("image", "IMAGE_PATH"), ("output_root", "OUTPUT_ROOT")):
        values[key] = resolve_path(os.environ.get(environment, values[key]))
    values["prompt_file"] = resolve_path(values["prompt_file"])
    values["port"] = int(os.environ.get("MMH3_PORT", values["port"]))
    if not 1024 <= values["port"] <= 65535:
        raise ValueError("端口必须在1024到65535之间。")
    values["seed"] = int(values["seed"])
    return values


def load_profile(path):
    profile = json.loads(resolve_path(path).read_text(encoding="utf-8"))
    cases = profile.get("cases", [])
    if not cases:
        raise ValueError("测试配置中没有cases。")
    names = set()
    for case in cases:
        name = case["name"]
        if not name or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in name) or name in names:
            raise ValueError("任务名称必须唯一，仅使用英文字母、数字、横线或下划线。")
        names.add(name)
        if (case["width"], case["height"]) != (1344, 768):
            raise ValueError("当前制作统一使用1344×768。")
        if case["steps"] != 4:
            raise ValueError("当前配置使用FastH3补丁，统一保持4步。")
        frames = case["frames"]
        if type(frames) is not int or not 73 <= frames <= 345 or (frames - 5) % 17:
            raise ValueError("帧数须符合17n+5，当前测试范围73到345帧。")
        case.setdefault("note", "")
    return profile


def main():
    parser = argparse.ArgumentParser(description="本地H3小说视频制作：1344×768，FastH3四步，常驻服务。")
    parser.add_argument("--config", help="本机配置文件，默认config.local.json或config.example.json")
    parser.add_argument("--profile", default="profiles/duration-tests.json", help="批次配置文件")
    parser.add_argument("--plan", action="store_true", help="只预览，不生成")
    parser.add_argument("--stop-server", action="store_true", help="停止本脚本记录的服务及其中正在生成的任务")
    parser.add_argument("--status", action="store_true", help="查看本机服务状态")
    args = parser.parse_args()
    values = load_settings(args.config)
    runtime = values["output_root"] / (".mmh3-server-%d" % values["port"])
    if args.stop_server:
        stop_server(runtime)
        return 0
    prompt = values["prompt_file"].read_text(encoding="utf-8")
    client = Client(values["port"], prompt, values["seed"])
    if args.status:
        print(json.dumps(client.status(), ensure_ascii=False, indent=2))
        return 0
    profile = load_profile(args.profile)
    cases = profile["cases"]
    if args.plan:
        print(profile["title"])
        for case in cases:
            print("%s: %d×%d，%d帧，约%.2f秒，%d步" % (case["name"], case["width"], case["height"], case["frames"], case["frames"] / 24, case["steps"]))
        print("首帧：" + str(values["image"]))
        print("输出：" + str(values["output_root"]))
        return 0
    if platform.system() != "Darwin" or int(platform.mac_ver()[0].split(".")[0]) < 26:
        raise RuntimeError("请在macOS 26或以上的Mac mini运行。")
    if not shutil.which("caffeinate"):
        raise RuntimeError("找不到caffeinate。")
    project = values["mmh3_dir"]
    binary = project / "target/release/mmh3"
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise RuntimeError("找不到已编译的程序：" + str(binary))
    image = values["image"]
    if not image.is_file() or image.stat().st_size == 0 or image.suffix.lower() not in (".png", ".jpg", ".jpeg"):
        raise RuntimeError("首帧图片不存在、为空或格式不支持：" + str(image))
    for relative in MODEL_FILES:
        path = project / "models" / relative
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError("缺少模型或文件为空：" + str(path))
    status = ensure_server(client, project, runtime)
    if status.get("generating") or status.get("queued"):
        raise RuntimeError("服务中还有未完成任务，请等它完成再运行本批次。")
    output = values["output_root"]
    output.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="qing-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-", dir=str(output)))
    json_write(run_dir / "plan.json", {"title": profile["title"], "cases": cases, "seed": values["seed"], "image": str(image), "image_sha256": hashlib.sha256(image.read_bytes()).hexdigest(), "prompt": prompt, "server": client.base, "initial_server_status": status})
    (run_dir / "prompt.txt").write_text(prompt, encoding="utf-8")
    print("输出目录：" + str(run_dir), flush=True)
    print("统一1344×768、4步、种子%d；%d段依次生成。" % (values["seed"], len(cases)), flush=True)
    print("首段可能包含加载。32GB内存下可能重新加载组件；长片段能否完成需实测。", flush=True)
    print("常驻服务保持运行并防止自动闲置睡眠，不用时请运行 bash scripts/stop-server.sh。", flush=True)
    rows = run_comparison(client, image, run_dir, cases, values["seed"], prompt)
    success = sum(row["state"] == "done" and bool(row["file"]) for row in rows)
    print("\n完成：%d/%d段已保存。" % (success, len(cases)), flush=True)
    print("播放对比：" + str(run_dir / "compare.html"), flush=True)
    print("参数和耗时：" + str(run_dir / "summary.csv"), flush=True)
    return 0 if success == len(cases) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n已停止提交后续任务；服务已接受的任务可能继续运行。停止服务：bash scripts/stop-server.sh", file=sys.stderr)
        sys.exit(130)
    except Exception as exc:
        print("\n错误：" + str(exc), file=sys.stderr)
        print("可运行 bash scripts/status.sh 查看服务；停止服务：bash scripts/stop-server.sh", file=sys.stderr)
        sys.exit(1)
