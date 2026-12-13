#!/bin/bash
# Restart only the configured local mmh3 listener. Interrupts its current jobs.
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
exec "$PYTHON_BIN" -u - "$ROOT_DIR" "$@" <<'PY'
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import time

sys.path.insert(0, sys.argv.pop(1))
from h3_runner import Client, ensure_server, load_settings, MODEL_FILES


def listeners(port):
    result = subprocess.run(['lsof', '-nP', '-t', '-iTCP:%d' % port, '-sTCP:LISTEN'], capture_output=True, text=True)
    if result.returncode not in (0, 1):
        raise RuntimeError('无法查询监听进程：' + result.stderr.strip())
    return sorted(set(int(line) for line in result.stdout.splitlines() if line.strip()))


def verify(pid, binary):
    result = subprocess.run(['ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True)
    if result.returncode:
        return False
    args = shlex.split(result.stdout.strip())
    if len(args) < 2 or Path(args[0]).resolve() != binary or args[1] != 'server':
        raise RuntimeError('端口被其他进程占用，拒绝停止PID %d：%s' % (pid, result.stdout.strip()))
    return True


def main():
    parser = argparse.ArgumentParser(description='重启配置的本地mmh3服务，会中断正在生成和排队的任务；不会自动重试视频任务。')
    parser.add_argument('--config', help='配置文件；默认config.local.json或config.example.json')
    args = parser.parse_args()
    if not shutil.which('lsof') or not shutil.which('caffeinate'):
        raise RuntimeError('此脚本用于macOS，需要lsof和caffeinate。')
    values = load_settings(args.config)
    project = values['mmh3_dir']
    binary = (project / 'target/release/mmh3').resolve()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise RuntimeError('找不到可执行mmh3：' + str(binary))
    missing = [str(project/'models'/name) for name in MODEL_FILES if not (project/'models'/name).is_file()]
    if missing:
        raise RuntimeError('模型文件缺失，尚未停止服务：\n' + '\n'.join(missing))
    runtime = values['output_root'] / ('.mmh3-server-%d' % values['port'])
    runtime.mkdir(parents=True, exist_ok=True)
    lock = runtime / 'restart.lock'
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise RuntimeError('已有重启操作或遗留锁：%s；确认没有重启脚本在运行后再删除此空目录。' % lock) from exc
    try:
        pids = listeners(values['port'])
        for pid in pids:
            verify(pid, binary)  # Validate all before signalling any process.
        if pids:
            print('重启将中断当前生成/排队任务；停止PID：' + ', '.join(map(str,pids)), flush=True)
        else:
            print('端口没有监听服务，直接启动。', flush=True)
        for pid in pids:
            if verify(pid, binary):
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
        deadline = time.monotonic() + 30
        while listeners(values['port']):
            if time.monotonic() >= deadline:
                raise RuntimeError('30秒后端口仍被占用，已停止重启流程；未强制kill。')
            time.sleep(1)
        # Wait for the old worker itself, not only the listening socket.
        while any(verify(pid, binary) for pid in pids):
            if time.monotonic() >= deadline:
                raise RuntimeError('旧服务尚未退出，未启动第二个服务。')
            time.sleep(1)
        client = Client(values['port'], '', values['seed'])
        ensure_server(client, project, runtime)
        print('服务已就绪：' + client.base, flush=True)
        print('服务日志：' + str(runtime/'server.log'), flush=True)
        print(json.dumps(client.status(), ensure_ascii=False, indent=2), flush=True)
        print('重启不会降低单次推理所需的峰值内存；视频任务需另行启动。', flush=True)
    finally:
        lock.rmdir()


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print('重启失败：' + (str(exc) or '用户中断'), file=sys.stderr)
        sys.exit(1)
PY
