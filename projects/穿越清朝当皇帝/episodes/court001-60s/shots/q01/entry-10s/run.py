#!/usr/bin/env python3
"""Independent q01 court entrance test; shares mmh3 client, keeps native audio."""
import argparse
import datetime
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.parse
import uuid

HERE = Path(__file__).resolve().parent
ROOT = next((p for p in HERE.parents if (p / 'h3_runner.py').is_file()), None)
if ROOT is None:
    raise RuntimeError('请从完整Agent仓库运行此测试包。')
sys.path.insert(0, str(ROOT))
from h3_runner import Client, ensure_server, load_settings, json_write


def load_plan():
    spec = json.loads((HERE / 'spec.json').read_text(encoding='utf-8'))
    if spec.get('resolution_requested', 'auto') == 'auto':
        from text_to_video import choose_resolution
        seconds = spec['requested_seconds']
        if not math.isfinite(seconds) or not 3 <= seconds <= 15:
            raise ValueError('自动分辨率镜头时长必须在3到15秒之间')
        frames = 5 + 17 * math.ceil((math.floor(seconds * 24 + 0.5) - 5) / 17)
        profile, selection = choose_resolution(frames, mode='image_to_video', requested_seconds=seconds)
        crop = profile['crop']
        spec.update(width=profile['generation_width'], height=profile['generation_height'],
                    output_size=[profile['output_width'], profile['output_height']],
                    crop=[profile['output_width'], profile['output_height'], crop['left'], crop['top']],
                    frames=frames, output_seconds=frames / 24, resolution=profile['id'],
                    resolution_selection=selection)
    if spec['steps'] != 4 or spec['fps'] != 24:
        raise ValueError('当前模型使用FastH3四步、24FPS')
    if any(type(spec[key]) is not int or spec[key] <= 0 or spec[key] % 32 for key in ('width', 'height')):
        raise ValueError('H3画布宽高必须是32的正整数倍')
    ow, oh, left, top = spec['crop']
    if [ow, oh] != spec['output_size'] or min(left, top) < 0 or left + ow > spec['width'] or top + oh > spec['height']:
        raise ValueError('成片尺寸或裁剪范围无效')
    if type(spec['frames']) is not int or spec['frames'] < 22 or (spec['frames'] - 5) % 17:
        raise ValueError('帧数必须符合H3的17n+5规则')
    assert (HERE / spec['first_frame']).is_file(), '缺少配置指定首帧'
    for cue in spec['overlays']:
        if not 0 <= cue['start'] < cue['end'] <= spec['frames'] / 24:
            raise ValueError('叠字时间越界：' + cue['text'])
        if any(c in cue['text'] for c in '{}\\\n\r'):
            raise ValueError('叠字不允许控制字符')
    return spec


RENDERER = ROOT / 'video-renderer' / 'render.mjs'


def check_renderer():
    if not shutil.which('node'):
        raise RuntimeError('缺少Node.js，请安装Node.js 22或更新版本。')
    if not (ROOT / 'video-renderer/node_modules/@remotion/renderer').is_dir():
        raise RuntimeError('请先执行 bash scripts/q01-entry.sh --setup 安装Remotion依赖。')
    subprocess.run(['node', str(RENDERER), '--check'], cwd=str(RENDERER.parent), check=True)


def finish(output, preview=False):
    command = ['node', str(RENDERER), str(output)] + (['--preview'] if preview else [])
    json_write(output / 'render-command.json', command)
    with (output / 'finish.log').open('w', encoding='utf-8') as log:
        process = subprocess.Popen(command, cwd=str(RENDERER.parent), stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, bufsize=1)
        try:
            for line in process.stdout:
                print(line, end='', flush=True); log.write(line); log.flush()
            code = process.wait()
        except BaseException:
            process.terminate(); process.wait()
            raise
    if code:
        raise RuntimeError('Remotion渲染失败，查看finish.log；已保存的原片不受影响。')
    return json.loads((output / 'remotion-result.json').read_text(encoding='utf-8'))


def generate(client, spec, output):
    job = client.submit(spec, HERE / spec['first_frame'])
    json_write(output / 'submitted.json', job)
    job_id = job.get('id')
    if not isinstance(job_id, str) or not job_id:
        raise RuntimeError('提交响应缺少任务ID；不会自动重复提交。')
    print('任务ID：' + job_id, flush=True)
    previous = None
    with (output / 'events.jsonl').open('w', encoding='utf-8') as log:
        while True:
            state = job.get('state')
            log.write(json.dumps(job, ensure_ascii=False) + '\n'); log.flush()
            marker = (state, job.get('step'), job.get('steps'))
            if marker != previous:
                print('状态：%s，采样：%s/%s' % marker, flush=True)
                previous = marker
            if state == 'failed':
                raise RuntimeError(str(job.get('error') or 'H3生成失败'))
            if state == 'done':
                break
            if state not in ('queued', 'running'):
                raise RuntimeError('未知任务状态：' + str(state))
            time.sleep(3)
            job = client.api('/v1/generations/' + urllib.parse.quote(job_id, safe=''))
    client.download(job_id, output / 'raw.mp4')
    return output / 'raw.mp4'


def main():
    global HERE
    parser = argparse.ArgumentParser(description='本地H3单镜测试：按镜头配置选择分辨率，H3原声与Remotion字幕。')
    parser.add_argument('--shot-dir', type=Path, help='独立镜头配置目录，默认q01测试包')
    parser.add_argument('--plan', action='store_true')
    parser.add_argument('--preview', action='store_true', help='仅用新首图输出静态包装预览，不调用H3、无声音')
    parser.add_argument('--names-only', action='store_true', help='仅叠人物竖排名牌，不添加后期对白字幕；保留原片已有文字和声音')
    parser.add_argument('--finish', type=Path, help='只给符合镜头尺寸和时长的raw.mp4原片叠字，不重新生成')
    parser.add_argument('--output', type=Path, help='新建输出目录，必须不存在')
    parser.add_argument('--config', help='复用Agent配置文件')
    args = parser.parse_args()
    if args.shot_dir:
        HERE = args.shot_dir.expanduser().resolve()
    spec = load_plan()
    spec['dialogue_subtitles'] = not args.names_only
    if args.plan:
        print(json.dumps(spec, ensure_ascii=False, indent=2)); return
    if args.preview and args.finish:
        raise RuntimeError('--preview与--finish不能同时使用')
    check_renderer()  # Check Node dependencies and browser before submitting H3.
    settings = load_settings(args.config)
    prompt = (HERE / 'video-prompt.en.txt').read_text(encoding='utf-8')
    client = Client(settings['port'], prompt, settings['seed'])
    if args.finish:
        source = args.finish.expanduser().resolve()
        if not source.is_file():
            raise RuntimeError('原片不存在：' + str(source))
    elif not args.preview:
        runtime = settings['output_root'] / ('.mmh3-server-%d' % settings['port'])
        status = ensure_server(client, settings['mmh3_dir'], runtime)
        if status.get('generating') or status.get('queued'):
            raise RuntimeError('服务仍有未完成任务；本次未提交，请等完成后再运行。')
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    output = (args.output.expanduser() if args.output else settings['output_root'] / spec.get('output_subdir', '穿越清朝当皇帝/court001-q01-entry') / stamp).resolve()
    output.mkdir(parents=True, exist_ok=False)
    print('输出目录：' + str(output), flush=True)
    for name in ('spec.json', 'video-prompt.en.txt', 'image-generation.json'):
        shutil.copy2(HERE / name, output / name)
    shutil.copy2(HERE / spec['first_frame'], output / 'first-frame.png')
    json_write(output / 'spec.json', spec)
    json_write(output / 'request.json', dict(spec, seed=settings['seed'], first_frame_sha256=hashlib.sha256((HERE/spec['first_frame']).read_bytes()).hexdigest(), prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest()))
    try:
        if args.finish:
            if source == output / 'raw.mp4':
                raise RuntimeError('原片和目标路径相同')
            shutil.copy2(source, output / 'raw.mp4')
        elif not args.preview:
            generate(client, spec, output)
        result = finish(output, args.preview)
        json_write(output / 'result.json', dict(state='done', **result))
        print('完成：' + result['file'], flush=True)
        print('请对照raw.mp4检查中文台词和声音（静态预览无H3音轨）；字幕为剧本预设时间，未经语音识别校时。', flush=True)
    except BaseException as exc:
        json_write(output / 'result.json', {'state': 'failed', 'error': str(exc), 'note': '客户端中断不会取消服务任务；不要盲目重复提交。'})
        print('失败目录：' + str(output), file=sys.stderr)
        raise


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print('错误：' + (str(exc) or '用户中断；服务任务可能仍在运行'), file=sys.stderr)
        sys.exit(1)
