#!/usr/bin/env python3
"""Independent q01 court entrance test; shares mmh3 client, keeps native audio."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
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
    assert (spec['width'], spec['height'], spec['frames'], spec['steps']) == (1280, 736, 243, 4)
    assert (HERE / 'first-frame.png').is_file(), '缺少first-frame.png'
    for cue in spec['overlays']:
        if not 0 <= cue['start'] < cue['end'] <= spec['frames'] / 24:
            raise ValueError('叠字时间越界：' + cue['text'])
        if any(c in cue['text'] for c in '{}\\\n\r'):
            raise ValueError('叠字不允许ASS控制字符')
    return spec


def timestamp(value, srt=False):
    ticks = round(value * (1000 if srt else 100))
    scale = 1000 if srt else 100
    seconds, fraction = divmod(ticks, scale)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return ('%02d:%02d:%02d,%03d' if srt else '%d:%02d:%02d.%02d') % (hours, minutes, seconds, fraction)


def overlays(spec, output):
    header = '''[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Heiti SC,34,&H00FFFFFF,&H00FFFFFF,&H00202020,&H80000000,0,0,0,0,100,100,0,0,1,2,1,2,35,35,32,1
Style: Name,Heiti SC,28,&H00CCEEFF,&H00CCEEFF,&H00202020,&H80000000,0,0,0,0,100,100,1,0,1,2,1,5,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    events, srt = [], []
    for cue in spec['overlays']:
        name = cue['kind'] == 'name'
        tag = ('{\\an5\\pos(%d,%d)\\fad(160,160)}' % tuple(cue['position'])) if name else '{\\fad(100,100)}'
        events.append('Dialogue: %d,%s,%s,%s,,0,0,0,,%s%s' % (
            int(name), timestamp(cue['start']), timestamp(cue['end']), 'Name' if name else 'Caption', tag, cue['text']))
        if not name:
            srt.append('%d\n%s --> %s\n%s\n' % (len(srt)+1, timestamp(cue['start'], True), timestamp(cue['end'], True), cue['text']))
    (output / 'overlay.ass').write_text(header + '\n'.join(events) + '\n', encoding='utf-8')
    (output / 'expected-dialogue.srt').write_text('\n'.join(srt), encoding='utf-8')


def package():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg
    except ImportError as exc:
        raise RuntimeError('缺少FFmpeg依赖。请用运行脚本的同一个Python执行：python3 -m pip install -r requirements.txt') from exc


def probe(module, path):
    reader = module.read_frames(str(path))
    try:
        meta = next(reader)
    finally:
        reader.close()
    count, duration = module.count_frames_and_secs(str(path))
    return meta, count, duration


def finish(source, output, spec, module):
    meta, count, duration = probe(module, source)
    if tuple(meta['size']) != (1280, 736) or count != 243 or abs(meta['fps']-24) > 0.01:
        raise RuntimeError('原片尺寸/帧数/FPS不符：%s，%s帧，%sFPS' % (meta['size'], count, meta['fps']))
    if not meta.get('audio_codec'):
        raise RuntimeError('原片没有音轨；请先检查H3生成结果。')
    overlays(spec, output)
    target = output / 'sample-720p.mp4'
    temporary = output / 'sample-720p.incomplete.mp4'
    command = [module.get_ffmpeg_exe(), '-hide_banner', '-nostdin', '-y', '-i', str(source),
               '-map', '0:v:0', '-map', '0:a:0', '-vf', 'crop=1280:720:0:8,ass=overlay.ass',
               '-c:v', 'libx264', '-crf', '18', '-preset', 'fast', '-pix_fmt', 'yuv420p',
               '-c:a', 'copy', '-movflags', '+faststart', str(temporary)]
    json_write(output / 'ffmpeg-command.json', command)
    with (output / 'finish.log').open('w', encoding='utf-8') as log:
        process = subprocess.run(command, cwd=str(output), stdout=log, stderr=subprocess.STDOUT)
    log_text = (output / 'finish.log').read_text(encoding='utf-8')
    if process.returncode or re.search(r'fontselect: failed to find.*glyph', log_text, re.I):
        raise RuntimeError('字幕合成失败或缺少中文字形，查看finish.log；raw.mp4仍保留。')
    final_meta, final_count, final_duration = probe(module, temporary)
    if tuple(final_meta['size']) != (1280,720) or final_count != count or abs(final_meta['fps']-24)>0.01 or not final_meta.get('audio_codec'):
        raise RuntimeError('成片尺寸/帧数/音轨校验失败，查看finish.log。')
    temporary.replace(target)
    return {'file': str(target), 'frames': final_count, 'seconds': final_duration, 'size': [1280,720], 'audio_transcript_verified': False, 'subtitle_timing': 'script_estimate_not_ASR'}


def generate(client, spec, output):
    job = client.submit(spec, HERE / 'first-frame.png')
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
    parser = argparse.ArgumentParser(description='q01新版上朝测试：243帧/10.125秒，720P，H3原生声音。')
    parser.add_argument('--plan', action='store_true')
    parser.add_argument('--finish', type=Path, help='只给已有1280x736原片叠字，不重新生成')
    parser.add_argument('--output', type=Path, help='新建输出目录，必须不存在')
    parser.add_argument('--config', help='复用Agent配置文件')
    args = parser.parse_args()
    spec = load_plan()
    if args.plan:
        print(json.dumps(spec, ensure_ascii=False, indent=2)); return
    module = package()  # Fail before submitting if postprocessing dependencies are absent.
    settings = load_settings(args.config)
    prompt = (HERE / 'video-prompt.en.txt').read_text(encoding='utf-8')
    client = Client(settings['port'], prompt, settings['seed'])
    if args.finish:
        source = args.finish.expanduser().resolve()
        if not source.is_file():
            raise RuntimeError('原片不存在：' + str(source))
    else:
        runtime = settings['output_root'] / ('.mmh3-server-%d' % settings['port'])
        status = ensure_server(client, settings['mmh3_dir'], runtime)
        if status.get('generating') or status.get('queued'):
            raise RuntimeError('服务仍有未完成任务；本次未提交，请等完成后再运行。')
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    output = (args.output.expanduser() if args.output else settings['output_root'] / '穿越清朝当皇帝/court001-q01-entry' / stamp).resolve()
    output.mkdir(parents=True, exist_ok=False)
    print('输出目录：' + str(output), flush=True)
    for name in ('spec.json', 'video-prompt.en.txt', 'first-frame.png', 'image-generation.json'):
        shutil.copy2(HERE / name, output / name)
    json_write(output / 'request.json', dict(spec, seed=settings['seed'], first_frame_sha256=hashlib.sha256((HERE/'first-frame.png').read_bytes()).hexdigest(), prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest()))
    try:
        if args.finish:
            if source == output / 'raw.mp4':
                raise RuntimeError('原片和目标路径相同')
            shutil.copy2(source, output / 'raw.mp4')
        else:
            generate(client, spec, output)
        result = finish(output / 'raw.mp4', output, spec, module)
        json_write(output / 'result.json', dict(state='done', **result))
        print('完成：' + result['file'], flush=True)
        print('请对照raw.mp4检查两轮中文请安和音乐；字幕为剧本预设时间，未经语音识别校时。', flush=True)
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
