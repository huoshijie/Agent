#!/usr/bin/env python3
"""Independent 600-second episode workflow; reuse the established H3/editor backend."""
import argparse
import datetime
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import uuid

import episode
import h3_runner as runner

EPISODE = 'projects/穿越清朝当皇帝/episodes/ep001-crash001'
FIELDS = ('integrated_multimodal_description:', 'overall_soundscape:', 'non_diegetic_music:')
FIRST = 'For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.'


def read_package():
    folder, manifest = episode.load_episode(EPISODE)
    scenes = json.loads((folder / 'scenes.json').read_text(encoding='utf-8'))['scenes']
    shots = manifest['shots']
    if len(shots) != 81 or sum(episode.edit_settings(s)['frames'] for s in shots) != 14400:
        raise ValueError('crash001应为81镜、600秒（14400帧）。')
    names = [s['name'] for s in shots]
    if len(scenes) != 12 or [n for sc in scenes for n in sc['shots']] != names:
        raise ValueError('12场与镜头顺序不一致。')
    cursor = 0
    by_name = {s['name']: s for s in shots}
    for sc in scenes:
        duration = sum(episode.edit_settings(by_name[n])['duration'] for n in sc['shots'])
        if sc['start'] != cursor or sc['duration'] != duration or sc['end'] != cursor + duration:
            raise ValueError('场次时间轴不一致：' + sc['name'])
        if any(by_name[n]['scene'] != sc['name'] for n in sc['shots']):
            raise ValueError('镜头场次归属不一致：' + sc['name'])
        cursor += duration
    return folder, manifest, scenes


def check_inputs(folder, manifest):
    records = json.loads((folder / 'image-generation.json').read_text(encoding='utf-8'))['images']
    hashes = {r['image']: r['sha256'] for r in records}
    checked = set()
    for shot in manifest['shots']:
        image = episode.inside(folder, shot['image'])
        if image not in checked:
            data = image.read_bytes()
            if len(data) < 24 or data[:8] != b'\x89PNG\r\n\x1a\n':
                raise ValueError('无效PNG首帧：' + str(image))
            width, height = struct.unpack('>II', data[16:24])
            if width < 1344 or height < 768 or abs(width / height - 16 / 9) > 0.01:
                raise ValueError('首帧须为至少1344×768的16:9图：' + str(image))
            if episode.fingerprint(image) != hashes.get(shot['image']):
                raise ValueError('首帧哈希改变，请审核并更新素材记录：' + shot['image'])
            checked.add(image)
        if shot['frames'] > 226:
            raise ValueError('当前版本避免已知243帧矩阵上限：' + shot['name'])
        prompt = episode.inside(folder, shot['prompt_file']).read_text(encoding='utf-8')
        positions = [prompt.find(f) for f in FIELDS]
        if not prompt.startswith(FIRST) or any(prompt.count(f) != 1 for f in FIELDS) or positions != sorted(positions):
            raise ValueError('H3 I2VA首帧指令或三字段不匹配：' + shot['name'])
        line = shot.get('expected_dialogue', '')
        if line and '<d>[Chinese] ' + line + '</d>' not in prompt:
            raise ValueError('提示词与中文台词记录不一致：' + shot['name'])
        if prompt.count('<d>') != int(bool(line)) or prompt.count('</d>') != int(bool(line)):
            raise ValueError('对白标签数量不一致：' + shot['name'])
    subprocess.run([episode.ffmpeg_executable(), '-v', 'error', '-version'], check=True, stdout=subprocess.DEVNULL)
    print('检查通过：81镜、600秒、%d张独立首帧与哈希、H3字段和FFmpeg；未启动H3。' % len(checked), flush=True)


def commands_for(names, skip_generation=False):
    commands = []
    if not skip_generation:
        commands += [['generate', name] for name in names]
    commands += [['collect', '--shots'] + names, ['assemble', '--shots'] + names]
    return commands


def episode_command(command, config=None):
    result = [sys.executable, '-u', str(runner.ROOT / 'episode.py'), '--episode', EPISODE]
    if config:
        result += ['--config', str(config)]
    return result + command


def snapshot(folder, manifest, names, target):
    target.mkdir(parents=True, exist_ok=False)
    for relative in ['shots.json', 'scenes.json', 'image-generation.json', 'sound/plan.json']:
        dest = target / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(folder / relative, dest)
    for shot in manifest['shots']:
        if shot['name'] in names:
            for key in ('image', 'prompt_file'):
                dest = target / shot[key]
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(episode.inside(folder, shot[key]), dest)
    runner.json_write(target / 'requested-shots.json', names)


def workflow(folder, manifest, names, config, skip, dry):
    commands = commands_for(names, skip)
    if dry:
        print('仅预览命令；未检查素材、未生成、未选片或拼接。')
        for command in commands:
            print(' '.join(episode_command(command, config)))
        return 0
    check_inputs(folder, manifest)
    settings = runner.load_settings(config)
    token = datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    work = episode.local_dir(settings, folder) / 'workflows' / token
    snapshot(folder, manifest, names, work / 'inputs')
    log_path = work / 'workflow.log'
    state = dict(state='running', stage='starting', shots=names, log=str(log_path))
    def status():
        state['updated'] = datetime.datetime.now().astimezone().isoformat()
        runner.json_write(work / 'status.json', state)
    status()
    print('工作流日志：' + str(log_path), flush=True)
    code = 1
    child = None
    try:
        with log_path.open('a', encoding='utf-8') as log:
            for command in commands:
                code = 1
                state['stage'] = ' '.join(command)
                status()
                heading = '\n[%s] %s\n' % (state['updated'], state['stage'])
                print(heading, end='', flush=True)
                log.write(heading); log.flush()
                child = subprocess.Popen(episode_command(command, config), cwd=runner.ROOT,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
                for line in child.stdout:
                    print(line, end='', flush=True)
                    log.write(line); log.flush()
                code = child.wait()
                child.stdout.close()
                child = None
                if code:
                    print('此步骤失败，后续生成、收集和拼接均已停止。服务中已提交任务可能继续运行。', flush=True)
                    return code
            code = 0
            print('所选镜头原声拼接完成；rough-cut.mp4路径见日志，仍需人工看听。', flush=True)
            return 0
    except KeyboardInterrupt:
        code = 130
        print('客户端已中断，服务中已提交任务可能继续运行。', file=sys.stderr)
        return code
    finally:
        if child is not None:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill(); child.wait()
            if child.stdout is not None:
                child.stdout.close()
        state.update(state='done' if code == 0 else 'failed', exit_code=code)
        status()


def main(argv=None):
    parser = argparse.ArgumentParser(description='crash001十分钟空难：先按场检查，再拼接全片')
    parser.add_argument('--config', help='本机配置文件，默认config.local.json或config.example.json')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('check'); sub.add_parser('plan')
    for name in ('all', 'scene'):
        p = sub.add_parser(name, help='检查→逐镜生成→收集→原声拼接，失败即停')
        if name == 'scene':
            p.add_argument('scene', help='A01至A12')
        p.add_argument('--skip-generation', action='store_true', help='只使用已有原片，collect会选最新匹配版本')
        p.add_argument('--dry-run', action='store_true', help='只打印命令，不检查或执行')
    p = sub.add_parser('generate', help='只生成一个镜头，不拼接')
    p.add_argument('shot')
    sub.add_parser('generate-all', help='只顺序生成全部81镜，不拼接')
    for name in ('collect', 'assemble'):
        p = sub.add_parser(name, help='转交原episode.py；省略--shots表示整集')
        p.add_argument('--shots', nargs='+')
    p = sub.add_parser('select', help='人工选定一个原片，不重新生成')
    p.add_argument('shot'); p.add_argument('video')
    p.add_argument('--start', type=float); p.add_argument('--duration', type=float)
    args = parser.parse_args(argv)
    folder, manifest, scenes = read_package()
    if args.command == 'check':
        check_inputs(folder, manifest); return 0
    if args.command == 'plan':
        for sc in scenes:
            print('%s %s | %d–%d秒 | %s–%s | %d镜' % (sc['name'], sc['title'], sc['start'], sc['end'], sc['shots'][0], sc['shots'][-1], len(sc['shots'])))
        print('共81镜，默认剪辑600秒；1344×768，24FPS，FastH3四步；尚未验证H3效果。')
        return 0
    if args.command in ('scene', 'all'):
        names = [s['name'] for s in manifest['shots']]
        if args.command == 'scene':
            match = next((sc for sc in scenes if sc['name'] == args.scene.upper()), None)
            if match is None:
                parser.error('场次应为A01至A12。')
            names = match['shots']
        return workflow(folder, manifest, names, args.config, args.skip_generation, args.dry_run)
    if args.command in ('generate', 'generate-all'):
        check_inputs(folder, manifest)
    command = [args.command]
    if args.command == 'generate':
        command += [args.shot]
    elif args.command in ('collect', 'assemble') and args.shots:
        command += ['--shots'] + args.shots
    elif args.command == 'select':
        command += [args.shot, args.video]
        for key in ('start', 'duration'):
            if getattr(args, key) is not None:
                command += ['--' + key, str(getattr(args, key))]
    return subprocess.run(episode_command(command, args.config), cwd=runner.ROOT).returncode


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print('错误：' + str(exc), file=sys.stderr)
        sys.exit(1)
