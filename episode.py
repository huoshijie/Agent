#!/usr/bin/env python3
"""Episode planning, single-shot generation, explicit take selection and silent assembly."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

import h3_runner as runner

DEFAULT_EPISODE = 'projects/穿越清朝当皇帝/episodes/ep001'


def inside(folder, relative):
    path = (folder / relative).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise ValueError('镜头素材路径必须在本集目录内：' + relative)
    return path


def load_episode(value):
    folder = runner.resolve_path(value)
    manifest = json.loads((folder / 'shots.json').read_text(encoding='utf-8'))
    # Reuse all generation parameter validation from the duration runner.
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / 'profile.json'
        runner.json_write(path, {'cases': manifest['shots']})
        runner.load_profile(path)
    for shot in manifest['shots']:
        for key in ('image', 'prompt_file'):
            inside(folder, shot[key])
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


def select_take(settings, folder, name, video):
    video = Path(video).expanduser().resolve()
    if not video.is_file() or video.suffix.lower() != '.mp4' or not video.stat().st_size:
        raise ValueError('请指定存在且非空的MP4文件。')
    path = selection_path(settings, folder)
    selected = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    selected[name] = {'file': str(video), 'sha256': fingerprint(video)}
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
        inputs.append((shot, video))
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
            'format': {'duration': seconds}, 'verified_by': 'imageio-ffmpeg'}


def assemble(settings, folder, manifest, only=None):
    inputs = selected_inputs(settings, folder, manifest, only)
    ffmpeg = ffmpeg_executable()
    output = local_dir(settings, folder) / ('edit-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6])
    output.mkdir(parents=True)
    # Normalize each selected clip first: mixed codecs, frame rates and absent audio are safe.
    # All intermediate file names are generated here, avoiding concat quoting of user paths.
    with tempfile.TemporaryDirectory(prefix='h3-edit-') as temporary:
        temp = Path(temporary)
        for i, (shot, video) in enumerate(inputs):
            subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-n', '-i', str(video),
                            '-map', '0:v:0', '-an', '-vf',
                            'scale=1344:768:force_original_aspect_ratio=decrease,pad=1344:768:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24,format=yuv420p',
                            '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
                            '-video_track_timescale', '24000', str(temp / ('clip%03d.mp4' % i))], check=True)
        listing = temp / 'concat.txt'
        listing.write_text(''.join("file 'clip%03d.mp4'\n" % i for i in range(len(inputs))), encoding='utf-8')
        incomplete = output / 'rough-cut.incomplete.mp4'
        subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-n', '-f', 'concat', '-safe', '1',
                        '-i', str(listing), '-map', '0:v:0', '-an', '-c:v', 'copy',
                        '-movflags', '+faststart', str(incomplete)], check=True)
        metadata = inspect_video(incomplete)
        incomplete.replace(output / 'rough-cut.mp4')
    runner.json_write(output / 'edit-report.json', {
        'title': manifest['title'], 'audio': 'none; silent rough cut',
        'shots': [{'name': s['name'], 'file': str(v), 'sha256': fingerprint(v)} for s, v in inputs],
        'metadata': metadata})
    print('无声粗剪已保存：' + str(output / 'rough-cut.mp4'))
    print('实际时长：%s秒。尚未添加旁白、音效和字幕。' % metadata['format']['duration'])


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
    select = commands.add_parser('select', help='选定一个镜头的视频版本，不生成')
    select.add_argument('shot')
    select.add_argument('video')
    edit = commands.add_parser('assemble', help='把已选片按剧本顺序拼接为无声粗剪')
    edit.add_argument('--shots', nargs='+', help='只预览指定镜头，按所给顺序；不填则要求全集选片齐全')
    args = parser.parse_args()
    folder, manifest = load_episode(args.episode)
    settings = runner.load_settings(args.config)
    if args.command == 'plan':
        print(manifest['title'])
        for shot in manifest['shots']:
            image = inside(folder, shot['image'])
            print('%s %s | %.2f秒 | %s' % (shot['name'], shot['title'], shot['frames']/24,
                                           '首帧已放入，请人工审核' if image.is_file() else '待制作首帧'))
        print('全片预计 %.2f秒；1344×768，24FPS，4步。' % (sum(s['frames'] for s in manifest['shots'])/24))
    elif args.command == 'generate':
        return generate(settings, folder, manifest, args.shot)
    elif args.command == 'select':
        find_shot(manifest, args.shot)
        select_take(settings, folder, args.shot, args.video)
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
