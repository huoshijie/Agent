#!/usr/bin/env python3
"""Episode planning, generation, take selection and assembly with optional native sound."""
import argparse
import datetime
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid
import wave

import h3_runner as runner

DEFAULT_EPISODE = 'projects/穿越清朝当皇帝/episodes/ep001-pilot002'


def inside(folder, relative):
    path = (folder / relative).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise ValueError('镜头素材路径必须在本集目录内：' + relative)
    return path


def load_episode(value):
    folder = runner.resolve_path(value)
    manifest = json.loads((folder / 'shots.json').read_text(encoding='utf-8'))
    if manifest.get('audio_mode', 'silent') not in ('silent', 'native_required'):
        raise ValueError('audio_mode只支持silent或native_required。')
    # Reuse all generation parameter validation from the duration runner.
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / 'profile.json'
        runner.json_write(path, {'cases': manifest['shots']})
        runner.load_profile(path)
    for shot in manifest['shots']:
        for key in ('image', 'prompt_file'):
            inside(folder, shot[key])
        edit = edit_settings(shot)
        if edit['end_frame'] is not None and edit['end_frame'] > shot['frames']:
            raise ValueError('镜头剪辑范围超过计划生成帧数：' + shot['name'])
    return folder, manifest


def find_shot(manifest, name):
    for shot in manifest['shots']:
        if shot['name'] == name:
            return shot
    raise ValueError('没有这个镜头：' + name)


def local_dir(settings, folder):
    # Stable per-episode key, independent of checkout path on different Macs.
    return settings['output_root'] / folder.parent.parent.name / folder.name


def selection_path(settings, folder):
    return local_dir(settings, folder) / 'selected.local.json'


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def edit_settings(shot, record=None):
    values = dict(shot.get('edit', {}))
    values.update((record or {}).get('edit', {}))
    start, duration = values.get('start', 0), values.get('duration')
    if type(start) not in (int, float) or not math.isfinite(start) or start < 0:
        raise ValueError('剪辑起点须为非负秒数。')
    if duration is not None and (type(duration) not in (int, float) or not math.isfinite(duration) or duration <= 0):
        raise ValueError('剪辑时长须为正秒数。')
    # Align to the output timeline; round to nearest 24FPS frame.
    start_frame = int(math.floor(start * 24 + 0.5))
    count = None if duration is None else int(math.floor(duration * 24 + 0.5))
    if duration is not None and count < 1:
        raise ValueError('剪辑时长不足一帧。')
    return {'start': start_frame / 24, 'duration': None if count is None else count / 24,
            'start_frame': start_frame, 'frames': count,
            'end_frame': None if count is None else start_frame + count}


def select_take(settings, folder, name, video, edit=None):
    video = Path(video).expanduser().resolve()
    if not video.is_file() or video.suffix.lower() != '.mp4' or not video.stat().st_size:
        raise ValueError('请指定存在且非空的MP4文件。')
    path = selection_path(settings, folder)
    selected = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    record = {'file': str(video), 'sha256': fingerprint(video)}
    if edit:
        edit_settings({'edit': edit})
        record['edit'] = edit
    selected[name] = record
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    runner.json_write(temporary, selected)
    temporary.replace(path)
    print('已选定 %s：%s' % (name, video))
    print('本机选片记录：' + str(path))


def selected_inputs(settings, folder, manifest, only=None):
    path = selection_path(settings, folder)
    selected = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    shots = manifest['shots'] if only is None else [find_shot(manifest, name) for name in only]
    inputs = []
    for shot in shots:
        record = selected.get(shot['name'])
        if not record:
            raise ValueError('未选片：%s。先用 select 指定已审核的视频。' % shot['name'])
        video = Path(record['file'])
        if not video.is_file() or fingerprint(video) != record['sha256']:
            raise ValueError('选片丢失或内容已改变，请重新select：' + shot['name'])
        effective = dict(shot)
        effective['edit'] = {k: v for k, v in edit_settings(shot, record).items() if k in ('start', 'duration')}
        inputs.append((effective, video))
    return inputs


def ffmpeg_package():
    # Lazy import: planning and H3 generation do not require video-editing dependencies.
    try:
        import imageio_ffmpeg
    except ImportError as exc:
        raise RuntimeError('缺少拼接依赖，请在项目目录执行：python3 -m pip install -r requirements.txt') from exc
    return imageio_ffmpeg


def ffmpeg_executable():
    return ffmpeg_package().get_ffmpeg_exe()


def inspect_video(path):
    package = ffmpeg_package()
    frames = package.read_frames(str(path))
    try:
        info = next(frames)
        next(frames)  # Require at least one actually decodable frame.
    finally:
        frames.close()
    if tuple(info.get('size', ())) != (1344, 768):
        raise RuntimeError('拼接结果尺寸检查未通过。')
    fps = float(info.get('fps', 0))
    if abs(fps - 24) > 0.001:
        raise RuntimeError('拼接结果帧率不是24FPS。')
    # Decode/count the output with bundled FFmpeg; no separate ffprobe is needed.
    count, seconds = package.count_frames_and_secs(str(path))
    if count <= 0 or seconds <= 0:
        raise RuntimeError('拼接结果没有有效视频帧或时长。')
    return {'streams': [{'codec_type': 'video', 'width': 1344, 'height': 768,
                         'avg_frame_rate': '24/1', 'frames': count}],
            'format': {'duration': count / fps, 'decoder_seconds': seconds}, 'verified_by': 'imageio-ffmpeg'}


def extract_audio(ffmpeg, video, output, duration, start=0):
    """Decode the required native track accurately; never hide missing/short audio."""
    command = [ffmpeg, '-nostdin', '-v', 'error', '-n', '-i', str(video), '-map', '0:a:0',
               '-af', 'aresample=48000,atrim=start=%.8f:duration=%.8f,asetpts=PTS-STARTPTS' % (start, duration),
               '-ac', '2', '-ar', '48000', '-c:a', 'pcm_s16le', str(output)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError('无法解码原生音轨：%s。请选用有声音的视频。FFmpeg：%s' % (video, result.stderr[-2000:]))
    with wave.open(str(output), 'rb') as audio:
        data = audio.readframes(audio.getnframes())
    frames = round(duration * 48000)
    if len(data) < (frames - 4800) * 4:
        raise RuntimeError('原生音轨长度不足：' + str(video))
    if not any(data):
        raise RuntimeError('原生音轨完全静音，请试听并重新生成：' + str(video))
    # Allow only normal codec rounding/padding, up to 0.1 seconds.
    data = data[:frames * 4].ljust(frames * 4, b'\0')
    with wave.open(str(output), 'wb') as audio:
        audio.setnchannels(2); audio.setsampwidth(2); audio.setframerate(48000)
        audio.writeframes(data)
    return output


def assemble(settings, folder, manifest, only=None):
    inputs = selected_inputs(settings, folder, manifest, only)
    ffmpeg = ffmpeg_executable()
    output = local_dir(settings, folder) / ('edit-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6])
    output.mkdir(parents=True)
    # Normalize each selected clip first: mixed codecs, frame rates and absent audio are safe.
    # All intermediate file names are generated here, avoiding concat quoting of user paths.
    segments = []
    native = manifest.get('audio_mode') == 'native_required'
    audio_parts = []
    with tempfile.TemporaryDirectory(prefix='h3-edit-') as temporary:
        temp = Path(temporary)
        for i, (shot, video) in enumerate(inputs):
            edit = edit_settings(shot)
            trim = 'trim=start_frame=%d' % edit['start_frame']
            if edit['end_frame'] is not None:
                trim += ':end_frame=%d' % edit['end_frame']
            filters = ('fps=24,scale=1344:768:force_original_aspect_ratio=decrease,'
                       'pad=1344:768:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,'
                       + trim + ',setpts=PTS-STARTPTS')
            clip = temp / ('clip%03d.mp4' % i)
            subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-n', '-i', str(video),
                            '-map', '0:v:0', '-an', '-vf', filters, '-r', '24', '-fps_mode', 'cfr',
                            '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
                            '-video_track_timescale', '24000', str(clip)], check=True)
            info = inspect_video(clip)
            actual = info['streams'][0]['frames']
            if edit['frames'] is not None and actual != edit['frames']:
                raise RuntimeError('%s素材不足：要截取%d帧，实际得到%d帧。请重新选片或调整起点/时长。'
                                   % (shot['name'], edit['frames'], actual))
            if native:
                decoded = extract_audio(ffmpeg, video, temp / ('audio%03d.wav' % i), actual / 24, edit['start'])
                faded = temp / ('faded%03d.wav' % i)
                subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-n', '-i', str(decoded),
                                '-af', 'afade=t=in:d=0.015,afade=t=out:st=%.8f:d=0.015' % (actual / 24 - 0.015),
                                '-c:a', 'pcm_s16le', str(faded)], check=True)
                with wave.open(str(faded), 'rb') as audio:
                    audio_parts.append(audio.readframes(audio.getnframes()))
            segments.append({'name': shot['name'], 'file': str(video), 'sha256': fingerprint(video),
                             'edit': edit, 'actual_frames': actual})
        listing = temp / 'concat.txt'
        listing.write_text(''.join("file 'clip%03d.mp4'\n" % i for i in range(len(inputs))), encoding='utf-8')
        incomplete = output / 'rough-cut.incomplete.mp4'
        command = [ffmpeg, '-nostdin', '-v', 'error', '-n', '-f', 'concat', '-safe', '1', '-i', str(listing)]
        if native:
            with wave.open(str(output / 'native.wav'), 'wb') as audio:
                audio.setnchannels(2); audio.setsampwidth(2); audio.setframerate(48000)
                for data in audio_parts:
                    audio.writeframes(data)
            command += ['-i', str(output / 'native.wav'), '-map', '0:v:0', '-map', '1:a:0',
                        '-c:a', 'aac', '-b:a', '192k', '-t', str(sum(s['actual_frames'] for s in segments) / 24)]
        else:
            command += ['-map', '0:v:0', '-an']
        subprocess.run(command + ['-c:v', 'copy', '-movflags', '+faststart', str(incomplete)], check=True)
        metadata = inspect_video(incomplete)
        if metadata['streams'][0]['frames'] != sum(item['actual_frames'] for item in segments):
            raise RuntimeError('拼接结果帧数与各段之和不一致，未标记为成片。')
        incomplete.replace(output / 'rough-cut.mp4')
    runner.json_write(output / 'edit-report.json', {
        'title': manifest['title'], 'audio': 'native_required' if native else 'silent',
        'manifest_sha256': fingerprint(folder / 'shots.json'),
        'shots': segments,
        'metadata': metadata})
    print(('保留H3原声的粗剪已保存：' if native else '无声粗剪已保存：') + str(output / 'rough-cut.mp4'))
    print('实际时长：%s秒。尚未添加后期旁白和字幕。' % metadata['format']['duration'])
    return output / 'rough-cut.mp4'


def collect_latest(settings, folder, manifest, only=None):
    """Explicit opt-in to latest successful takes of this exact image/prompt/profile."""
    shots = manifest['shots'] if only is None else [find_shot(manifest, name) for name in only]
    plans = list(settings['output_root'].glob('qing-*/plan.json'))
    found = []
    for shot in shots:
        candidates = []
        prompt = inside(folder, shot['prompt_file']).read_text(encoding='utf-8')
        image_hash = fingerprint(inside(folder, shot['image']))
        for plan_path in plans:
            try:
                plan = json.loads(plan_path.read_text(encoding='utf-8'))
                if (plan.get('title') != manifest['title'] + ' / ' + shot['name']
                        or plan.get('prompt') != prompt or plan.get('image_sha256') != image_hash
                        or plan.get('seed') != shot.get('seed', settings['seed'])):
                    continue
                for row in json.loads((plan_path.parent / 'results.json').read_text(encoding='utf-8')):
                    if (row.get('state') != 'done' or not row.get('file')
                            or any(row.get(k) != shot[k] for k in ('name', 'width', 'height', 'frames', 'steps'))):
                        continue
                    video = (plan_path.parent / row['file']).resolve()
                    if video.parent == plan_path.parent.resolve() and video.is_file():
                        candidates.append(video)
            except (OSError, ValueError, TypeError):
                continue
        if not candidates:
            raise ValueError('未找到当前图片、提示词和参数对应的成功视频：%s。请先生成；旧版片段不能复用。' % shot['name'])
        found.append((shot['name'], max(candidates, key=lambda p: p.stat().st_mtime)))
    for name, video in found:
        select_take(settings, folder, name, video)
    print('已按明确请求收集最新成功版本；这不代表人物、动作或原声已通过人工审核。')


def generate(settings, folder, manifest, name):
    shot = find_shot(manifest, name)
    image = inside(folder, shot['image'])
    prompt = inside(folder, shot['prompt_file'])
    if not image.is_file():
        raise ValueError('首帧尚未制作，请先保存图片：' + str(image))
    if not prompt.is_file() or not prompt.read_text(encoding='utf-8').strip():
        raise ValueError('提示词缺失或为空：' + str(prompt))
    # Delegate to the existing runner: no parallel model server or duplicate inference code.
    with tempfile.TemporaryDirectory(prefix='h3-shot-') as temporary:
        temp = Path(temporary)
        config = dict(settings)
        config.update(image=image, prompt_file=prompt, seed=shot.get('seed', settings['seed']))
        # Keep the same output root and server record so status/stop scripts still work.
        runner.json_write(temp / 'config.json', {k: str(v) if isinstance(v, Path) else v for k, v in config.items()})
        runner.json_write(temp / 'profile.json', {'title': manifest['title'] + ' / ' + name, 'cases': [shot]})
        result = subprocess.run([sys.executable, '-u', str(runner.ROOT / 'h3_runner.py'),
                                 '--config', str(temp / 'config.json'), '--profile', str(temp / 'profile.json')])
        return result.returncode


def main():
    parser = argparse.ArgumentParser(description='第一集逐镜头制作与选片拼接')
    parser.add_argument('--episode', default=DEFAULT_EPISODE, help='相对仓库根目录的分集目录')
    parser.add_argument('--config', help='本机配置文件')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('plan', help='查看顺序、预计时长和素材状态')
    gen = commands.add_parser('generate', help='只生成一个镜头')
    gen.add_argument('shot')
    commands.add_parser('generate-all', help='依次生成本版所有镜头，失败即停止')
    collect = commands.add_parser('collect', help='显式选取当前图片、提示词、参数对应的最新成功版本；仍需看片')
    collect.add_argument('--shots', nargs='+', help='只收集指定镜头')
    select = commands.add_parser('select', help='选定一个镜头的视频版本，不生成')
    select.add_argument('shot')
    select.add_argument('video')
    select.add_argument('--start', type=float, help='覆盖本镜头的剪辑起点，秒')
    select.add_argument('--duration', type=float, help='覆盖本镜头的使用时长，秒')
    edit = commands.add_parser('assemble', help='按顺序拼接；依本集配置保留原声或静音')
    edit.add_argument('--shots', nargs='+', help='只预览指定镜头，按所给顺序；不填则要求全集选片齐全')
    args = parser.parse_args()
    folder, manifest = load_episode(args.episode)
    settings = runner.load_settings(args.config)
    if args.command == 'plan':
        print(manifest['title'])
        for shot in manifest['shots']:
            image = inside(folder, shot['image'])
            edit = edit_settings(shot)
            label = '生成%.2f秒' % (shot['frames']/24)
            if edit['duration'] is not None:
                label += ' → 从%.2f秒截取%.2f秒' % (edit['start'], edit['duration'])
            print('%s %s | %s | %s' % (shot['name'], shot['title'], label,
                                           '首帧已放入，请人工审核' if image.is_file() else '待制作首帧'))
        print('生成素材合计 %.2f秒；1344×768，24FPS，4步。' % (sum(s['frames'] for s in manifest['shots'])/24))
        if all(edit_settings(s)['duration'] is not None for s in manifest['shots']):
            print('默认剪辑合计 %.2f秒；实际选片可覆盖剪辑起点和时长。' % sum(edit_settings(s)['duration'] for s in manifest['shots']))
    elif args.command == 'generate':
        return generate(settings, folder, manifest, args.shot)
    elif args.command == 'generate-all':
        for shot in manifest['shots']:
            code = generate(settings, folder, manifest, shot['name'])
            if code:
                return code
    elif args.command == 'collect':
        collect_latest(settings, folder, manifest, args.shots)
    elif args.command == 'select':
        find_shot(manifest, args.shot)
        edit = {key: getattr(args, key) for key in ('start', 'duration') if getattr(args, key) is not None}
        select_take(settings, folder, args.shot, args.video, edit=edit)
    elif args.command == 'assemble':
        if args.shots and len(set(args.shots)) != len(args.shots):
            raise ValueError('预览镜头不能重复。')
        assemble(settings, folder, manifest, args.shots)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print('已停止客户端；已提交的生成任务可能仍在服务中运行。', file=sys.stderr)
        sys.exit(130)
    except Exception as exc:
        print('错误：' + str(exc), file=sys.stderr)
        sys.exit(1)
