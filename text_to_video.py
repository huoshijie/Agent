#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate a local H3 video from a UTF-8 text file, with exact output sizing."""
import argparse
import datetime
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import time
import urllib.parse
import uuid

import episode
import h3_runner as runner

FIELDS = ('integrated_multimodal_description:', 'overall_soundscape:', 'non_diegetic_music:')
RESOLUTIONS = ('1080p', '800p', '768p', '720p', '640p', '576p')


def load_resolution_config(profile_path=None):
    path = runner.resolve_path(profile_path or 'profiles/resolution-duration.json')
    data = path.read_bytes()
    config = json.loads(data.decode('utf-8'))
    if config.get('schema_version') != 2:
        raise ValueError('分辨率制作配置须为schema_version 2；旧实测记录不能作为选档配置')
    if config.get('environment', {}).get('fps') != 24 or config['environment'].get('steps') != 4:
        raise ValueError('分辨率配置必须匹配24FPS、FastH3四步')
    profiles = config.get('profiles')
    if not isinstance(profiles, list) or not profiles:
        raise ValueError('配置缺少profiles')
    names = set()
    for profile in profiles:
        name = profile.get('id')
        if not isinstance(name, str) or not name or name in names:
            raise ValueError('配置档位id缺失或重复')
        names.add(name)
        keys = ('output_width','output_height','generation_width','generation_height')
        if any(type(profile.get(k)) is not int or profile[k] <= 0 for k in keys):
            raise ValueError('档位尺寸无效：' + name)
        if profile['generation_width'] % 32 or profile['generation_height'] % 32:
            raise ValueError('生成画布宽高须为32的倍数：' + name)
        crop = profile.get('crop', {})
        if any(type(crop.get(k)) is not int or crop[k] < 0 for k in ('left','right','top','bottom')):
            raise ValueError('裁剪配置无效：' + name)
        if (profile['generation_width']-crop['left']-crop['right'] != profile['output_width']
                or profile['generation_height']-crop['top']-crop['bottom'] != profile['output_height']):
            raise ValueError('裁剪尺寸与输出尺寸不匹配：' + name)
        if any(profile[k] % 2 for k in ('output_width','output_height')) or crop['left'] % 2 or crop['top'] % 2:
            raise ValueError('yuv420p尺寸和裁剪起点须为偶数：' + name)
        if not isinstance(profile.get('generation_modes'),list):
            raise ValueError('档位缺少generation_modes：' + name)
    rules = config.get('rules')
    if not isinstance(rules,list) or not rules:
        raise ValueError('配置缺少时长区间rules')
    previous = 0
    for rule in rules:
        bound = rule.get('max_request_seconds')
        if type(bound) not in (int,float) or not math.isfinite(bound) or bound <= previous:
            raise ValueError('时长区间上限必须有限、为正并严格递增')
        if rule.get('resolution') not in names:
            raise ValueError('时长规则引用不存在的档位')
        previous = bound
    return config, path, data


def choose_resolution(frames, profile_path=None, mode='text_to_video', requested_seconds=None):
    config,path,data = load_resolution_config(profile_path)
    if type(requested_seconds) not in (int,float) or not math.isfinite(requested_seconds) or requested_seconds <= 0:
        raise ValueError('必须提供请求时长requested_seconds，不能用补帧后时长选档')
    expected = 5 + 17 * math.ceil((math.floor(requested_seconds*24+0.5)-5)/17)
    if type(frames) is not int or frames != expected:
        raise ValueError('生成帧数与请求时长不匹配')
    rule = next((r for r in config['rules'] if requested_seconds <= r['max_request_seconds']),None)
    if rule is None:
        raise ValueError('请求时长超过统一配置范围；请拆分镜头')
    selected = next(p for p in config['profiles'] if p['id'] == rule['resolution'])
    if mode not in selected['generation_modes']:
        raise ValueError('配置档位不支持生成模式：' + mode)
    return selected, {'strategy':'requested_seconds_intervals','mode':mode,'requested_seconds':requested_seconds,
                      'required_generation_frames':frames,'rule':rule,'profile_path':str(path),
                      'profile_sha256':hashlib.sha256(data).hexdigest(),'selected_profile':selected,
                      'verification_note':config.get('verification_note','')}


def make_plan(text_file, seconds, resolution='auto', profile_path=None):
    path = Path(text_file).expanduser().resolve()
    text = path.read_text(encoding='utf-8-sig').strip()
    if not text:
        raise ValueError('TXT内容为空。')
    if not math.isfinite(seconds) or not 3 <= seconds <= 15:
        raise ValueError('单次测试时长须在3至15秒之间；较长或1080p任务可能触发旧mmh3限制。')
    requested_frames = int(math.floor(seconds * 24 + 0.5))
    frames = 5 + 17 * math.ceil((requested_frames - 5) / 17)
    requested_resolution = resolution
    selection = None
    if resolution == 'auto':
        selected, selection = choose_resolution(frames, profile_path, requested_seconds=seconds)
        resolution = selected['id']
        width, height = selected['output_width'], selected['output_height']
        generated_width, generated_height = selected['generation_width'], selected['generation_height']
        crop = selected['crop']
    else:
        config, _, _ = load_resolution_config(profile_path)
        selected = next((p for p in config['profiles'] if p['id'] == resolution), None)
        if selected is None:
            raise ValueError('配置缺少分辨率档位：' + resolution)
        width, height = selected['output_width'], selected['output_height']
        generated_width, generated_height = selected['generation_width'], selected['generation_height']
        crop = selected['crop']
    if any(label in text for label in ('<Picture', '<Video', '<Audio')):
        raise ValueError('此入口只传文字，请移除需要图片/音视频输入的引用标签。')
    if any(field in text for field in FIELDS):
        positions = [text.find(f) for f in FIELDS]
        if any(text.count(f) != 1 for f in FIELDS) or positions != sorted(positions) or positions[0] != 0:
            raise ValueError('结构化提示词必须从integrated_multimodal_description开始，三字段各一次并按官方顺序排列。')
        prompt = text
    else:
        prompt = ('integrated_multimodal_description: [Shot 1] One continuous %.4f-second shot. '
                  'Follow the scene, style, subjects and actions requested below; preserve any explicitly requested dialogue and language. '
                  'Complete essential actions and any dialogue before %.4f seconds, then sustain the resulting state naturally through the generated tail. '
                  'No unrequested on-screen text or extra dialogue.\n%s\n\n'
                  'overall_soundscape: Natural ambient and physical action sounds appropriate to the described location and actions continue throughout. '
                  'Keep explicitly requested speech clear, without unrelated background conversation.\n\n'
                  'non_diegetic_music: N/A') % (frames / 24, requested_frames / 24, text)
    return dict(mode='text-to-video', text_file=str(path), input_text=text, prompt=prompt,
                requested_seconds=seconds, requested_frames=requested_frames,
                requested_aligned_seconds=requested_frames / 24,
                output_seconds=frames / 24, output_frames=frames, generation_frames=frames,
                generation_seconds=frames / 24, generation_width=generated_width,
                generation_height=generated_height, output_width=width, output_height=height,
                steps=4, resolution=resolution, resolution_requested=requested_resolution,
                resolution_selection=selection, crop=crop, fps=24)


def submit_text(client, plan, seed):
    # Send only text fields; never attach first-frame or reference media.
    boundary = 'mmh3-text-' + uuid.uuid4().hex
    fields = dict(prompt=plan['prompt'], width=plan['generation_width'], height=plan['generation_height'],
                  frames=plan['generation_frames'], steps=plan['steps'], seed=seed, patch=runner.PATCH)
    body = b''.join(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' %
                     (boundary, key, value)).encode('utf-8') for key, value in fields.items())
    body += ('--%s--\r\n' % boundary).encode('ascii')
    return client.api('/v1/generations', body, 'multipart/form-data; boundary=' + boundary)


def finish_video(raw, output, plan, ffmpeg, log_path):
    package = episode.ffmpeg_package()
    stream = package.read_frames(str(raw))
    try:
        meta = next(stream)
    finally:
        stream.close()
    if tuple(meta['size']) != (plan['generation_width'], plan['generation_height']):
        raise RuntimeError('原片尺寸与请求不一致：%s；不会通过放大伪装成1080p。' % (meta['size'],))
    count, _ = package.count_frames_and_secs(str(raw))
    if count != plan['generation_frames'] or abs(meta['fps'] - 24) > 0.01:
        raise RuntimeError('原片帧数与计划不一致或帧率不是24FPS；不会通过截断或补帧修正。')
    crop_settings = plan.get('crop', {})
    x = crop_settings.get('left', (plan['generation_width'] - plan['output_width']) // 2)
    y = crop_settings.get('top', (plan['generation_height'] - plan['output_height']) // 2)
    crop = 'crop=%d:%d:%d:%d' % (plan['output_width'], plan['output_height'], x, y)
    command = [ffmpeg, '-nostdin', '-y', '-i', str(raw), '-map', '0:v:0', '-map', '0:a:0?',
               '-vf', crop,
               '-c:v', 'libx264', '-preset', 'fast', '-crf', '18', '-pix_fmt', 'yuv420p',
               '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', str(output)]
    with log_path.open('w', encoding='utf-8') as log:
        subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT)
    stream = package.read_frames(str(output))
    try:
        meta = next(stream)
    finally:
        stream.close()
    count, _ = package.count_frames_and_secs(str(output))
    if tuple(meta['size']) != (plan['output_width'], plan['output_height']) or count != plan['output_frames'] or abs(meta['fps'] - 24) > 0.01:
        raise RuntimeError('最终视频尺寸、帧数或帧率校验失败；原片与FFmpeg日志已保留。')


def main(argv=None):
    parser = argparse.ArgumentParser(description='本地H3纯文生视频；默认按统一配置的请求时长区间选择分辨率。')
    parser.add_argument('--text-file', required=True, help='UTF-8 TXT文件绝对或相对当前终端的路径')
    parser.add_argument('--seconds', required=True, type=float, help='请求秒数（3–15）；输出保留17n+5规则补齐后的完整时长')
    parser.add_argument('--resolution', choices=['auto'] + list(RESOLUTIONS), default='auto',
                        help='默认auto；也可手动指定档位，手动模式不限制时长边界')
    parser.add_argument('--resolution-profile', help='auto使用的JSON配置；相对路径以仓库为准')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--config', help='沿用仓库本机配置；相对路径以仓库为基准')
    parser.add_argument('--output-dir', help='结果父目录；相对路径以当前终端为基准')
    parser.add_argument('--plan', action='store_true', help='只显示参数与实际提示词，不检查FFmpeg或提交任务')
    args = parser.parse_args(argv)
    plan = make_plan(args.text_file, args.seconds, args.resolution, args.resolution_profile)
    plan.update(seed=args.seed, patch=runner.PATCH)
    if args.plan:
        print(json.dumps(plan, ensure_ascii=False, indent=2)); return 0
    ffmpeg = episode.ffmpeg_executable()
    subprocess.run([ffmpeg, '-version'], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    settings = runner.load_settings(args.config)
    parent = Path(args.output_dir).expanduser().resolve() if args.output_dir else settings['output_root'] / 'text-to-video'
    token = datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    folder = parent / token
    folder.mkdir(parents=True, exist_ok=False)
    runner.json_write(folder / 'request.json', plan)
    (folder / 'input.txt').write_text(plan['input_text'] + '\n', encoding='utf-8')
    (folder / 'prompt.used.txt').write_text(plan['prompt'] + '\n', encoding='utf-8')
    result = dict(state='starting', job_id=None, output=None)
    print('日志与输出目录：' + str(folder), flush=True)
    print('请求%.4f秒；保留完整生成时长，不截掉尾部。' % plan['requested_seconds'], flush=True)
    if plan['resolution_requested'] == 'auto':
        print('按统一时长配置选择：%s；%d个生成帧，使用请求时长而非补帧后时长选档。' %
              (plan['resolution'], plan['generation_frames']), flush=True)
    else:
        print('手动指定：%s；尺寸仍读取统一配置，跳过自动时长区间。' % plan['resolution'], flush=True)
    print('生成%d×%d，%d帧（%.4f秒）→输出%d×%d，%.4f秒；四步。' %
          (plan['generation_width'], plan['generation_height'], plan['generation_frames'], plan['generation_seconds'],
           plan['output_width'], plan['output_height'], plan['output_seconds']), flush=True)
    print('1080p和较长片段仍受本机内存及旧mmh3矩阵上限影响；失败不自动重试。', flush=True)
    client = runner.Client(settings['port'], plan['prompt'], args.seed)
    try:
        status = runner.ensure_server(client, settings['mmh3_dir'], settings['output_root'] / ('.mmh3-server-%d' % settings['port']))
        if status.get('generating') or status.get('queued', 0):
            raise RuntimeError('服务中还有任务；请等它完成，不要重复启动。')
        # Persist intent before POST: connection loss never triggers an automatic duplicate POST.
        result['state'] = 'submitting'; runner.json_write(folder / 'result.json', result)
        job = submit_text(client, plan, args.seed)
        job_id = job.get('id')
        if not isinstance(job_id, str) or not job_id:
            raise RuntimeError('提交响应缺少任务ID；请先查看服务任务，不要盲目重试。')
        result['job_id'] = job_id
        print('任务ID：' + job_id, flush=True)
        runner.json_write(folder / 'result.json', dict(result, state=job.get('state')))
        previous = None
        with (folder / 'events.jsonl').open('w', encoding='utf-8') as log:
            while True:
                state = job.get('state')
                if state not in ('queued', 'running', 'done', 'failed'):
                    raise RuntimeError('未知任务状态：' + str(state))
                marker = (state, job.get('step'), job.get('steps'))
                if marker != previous:
                    print('状态：%s；采样：%s/%s' % marker, flush=True)
                    log.write(json.dumps(job, ensure_ascii=False) + '\n'); log.flush(); previous = marker
                if state == 'failed':
                    raise RuntimeError(str(job.get('error') or '服务器报告生成失败'))
                if state == 'done':
                    break
                time.sleep(2)
                job = client.api('/v1/generations/' + urllib.parse.quote(job_id, safe=''))
        result.update(state='downloading', server_seconds=job.get('seconds'))
        raw = folder / 'raw.mp4'
        client.download(job_id, raw)
        result['state'] = 'finishing'; runner.json_write(folder / 'result.json', result)
        output = folder / 'video.mp4'
        temporary_output = folder / 'video.incomplete.mp4'
        finish_video(raw, temporary_output, plan, ffmpeg, folder / 'ffmpeg.log')
        temporary_output.replace(output)
        result.update(state='done', output=str(output))
        print('视频已生成：' + str(output), flush=True)
        return 0
    except BaseException as exc:
        result.update(state='interrupted' if isinstance(exc, KeyboardInterrupt) else 'failed', error=str(exc) or '客户端中断；服务任务可能仍在运行。')
        raise
    finally:
        runner.json_write(folder / 'result.json', result)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print('客户端已停止；服务中已提交任务可能继续运行。', file=sys.stderr); sys.exit(130)
    except Exception as exc:
        print('错误：' + str(exc), file=sys.stderr); sys.exit(1)
