#!/usr/bin/env python3
"""Finish the current pilot with native H3 audio, optional narration and subtitles."""
import argparse
import datetime
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid
import wave

import episode
import h3_runner as runner

PILOT = 'projects/穿越清朝当皇帝/episodes/ep001-pilot002'
SAMPLE_RATE = 48000


def load_timeline(folder, shot_frames=None):
    path = folder / 'sound/timeline.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    if data.get('fps') != 24:
        raise ValueError('声音方案帧率必须为24FPS。')
    manifest = json.loads((folder / 'shots.json').read_text(encoding='utf-8'))
    offsets, lengths, total = {}, {}, 0
    for shot in manifest['shots']:
        frames = (shot_frames or {}).get(shot['name'], episode.edit_settings(shot)['frames'])
        if type(frames) is not int or frames <= 0:
            raise ValueError('声音时间轴需要每镜头的有效剪辑帧数。')
        offsets[shot['name']], lengths[shot['name']] = total / 24, frames / 24
        total += frames
    data.update(duration=total / 24, frames=total)
    previous = 0
    for cue in data['cues']:
        name = cue['shot']
        if name not in offsets:
            raise ValueError('声音时间轴引用了不存在的镜头：' + name)
        start, end = cue['offset'], cue['until']
        if not all(type(n) in (int, float) and math.isfinite(n) for n in (start, end)):
            raise ValueError('旁白时间必须是有限数字。')
        if not 0 <= start < end <= lengths[name] or end - start <= 0.08:
            raise ValueError('镜头%s的旁白时段超过实际剪辑长度，请调整offset/until。' % name)
        start, end = offsets[name] + start, offsets[name] + end
        if not previous <= start < end <= data['duration'] or not cue['text'].strip():
            raise ValueError('旁白时间重叠、越界或文字为空。')
        cue.update(start=start, end=end)
        previous = end
    if not data['cues']:
        raise ValueError('旁白时间轴为空。')
    return data


def chinese_voices():
    if not shutil.which('say'):
        raise RuntimeError('配音需要macOS自带的say命令，请在Mac mini运行。')
    listing = subprocess.run(['say', '-v', '?'], check=True, capture_output=True, text=True).stdout
    return [m.group(1).strip() for line in listing.splitlines()
            if (m := re.match(r'^(.*?)\s+zh_CN\s+#', line))]


def choose_voice(requested, voices):
    if requested:
        if requested not in voices:
            raise ValueError('未找到指定的普通话声音。先运行 bash scripts/pilot.sh finish --list-voices')
        return requested
    for prefix in ('Eddy', 'Reed', 'Tingting'):
        for name in voices:
            if name == prefix or name.startswith(prefix + ' '):
                return name
    if voices:
        return voices[0]
    raise RuntimeError('没有可用的普通话声音。请在系统设置的朗读/语音声音管理中下载中文声音，再运行 --list-voices。')


def cut_report(source, folder):
    path = source.parent / 'edit-report.json'
    if not path.is_file():
        raise ValueError('粗剪旁边缺少edit-report.json；请用新版 assemble 生成带原声的粗剪。')
    report = json.loads(path.read_text(encoding='utf-8'))
    manifest = json.loads((folder / 'shots.json').read_text(encoding='utf-8'))
    if (report.get('manifest_sha256') != episode.fingerprint(folder / 'shots.json')
            or report.get('audio') != 'native_required'
            or [s['name'] for s in report['shots']] != [s['name'] for s in manifest['shots']]):
        raise ValueError('粗剪不是当前完整版本或没有保留原声，请重新 assemble。')
    return report


def find_cut(settings, folder):
    expected = [shot['name'] for shot in json.loads((folder / 'shots.json').read_text(encoding='utf-8'))['shots']]
    candidates = sorted(episode.local_dir(settings, folder).glob('edit-*/edit-report.json'),
                        key=lambda p: p.stat().st_mtime, reverse=True)
    for path in candidates:
        try:
            report = json.loads(path.read_text(encoding='utf-8'))
            if ([shot['name'] for shot in report['shots']] == expected
                    and report.get('manifest_sha256') == episode.fingerprint(folder / 'shots.json')
                    and report.get('audio') == 'native_required'
                    and (path.parent / 'rough-cut.mp4').is_file()):
                return path.parent / 'rough-cut.mp4'
        except (ValueError, KeyError, TypeError):
            continue
    raise ValueError('找不到当前版本的完整带原声粗剪。六段选好后先运行 bash scripts/pilot.sh assemble；'
                     '已有其他位置的粗剪可用 finish --input "/完整路径/rough-cut.mp4"。')


def run_logged(command, log, cwd=None):
    with log.open('a', encoding='utf-8') as stream:
        stream.write('\nCOMMAND ' + json.dumps([str(x) for x in command], ensure_ascii=False) + '\n')
        stream.flush()
        result = subprocess.run(command, cwd=cwd, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError('声音/字幕处理失败，查看日志：' + str(log))


def read_pcm(path):
    with wave.open(str(path), 'rb') as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, SAMPLE_RATE):
            raise RuntimeError('旁白中间文件不是48kHz单声道16位PCM：' + str(path))
        content = audio.readframes(audio.getnframes())
    if not content or not any(content):
        raise RuntimeError('系统配音生成了空音频，请检查中文声音是否可用：' + str(path))
    return content


def write_pcm(path, content):
    with wave.open(str(path), 'wb') as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(SAMPLE_RATE)
        audio.writeframes(content)


def narrate(ffmpeg, output, timeline, voice, rate, log):
    audio_dir = output / 'speech'
    audio_dir.mkdir()
    full = bytearray(round(timeline['duration'] * SAMPLE_RATE) * 2)
    reports = []
    for index, cue in enumerate(timeline['cues'], 1):
        print('配音 %d/%d：%s' % (index, len(timeline['cues']), cue['text']), flush=True)
        stem = audio_dir / ('line%02d' % index)
        text = stem.with_suffix('.txt')
        text.write_text(cue['text'], encoding='utf-8')
        source, raw, fitted = (stem.with_suffix(ext) for ext in ('.aiff', '.raw.wav', '.wav'))
        run_logged(['say', '-v', voice, '-r', str(rate), '-f', str(text), '-o', str(source)], log)
        run_logged([ffmpeg, '-nostdin', '-v', 'warning', '-n', '-i', str(source),
                    '-ac', '1', '-ar', str(SAMPLE_RATE), '-c:a', 'pcm_s16le', str(raw)], log)
        duration = len(read_pcm(raw)) / (2 * SAMPLE_RATE)
        slot = cue['end'] - cue['start']
        speed = max(1.0, duration / (slot - 0.08))
        if speed > 1.25:
            raise ValueError('第%d句配音%.2f秒，超出%.2f秒时段。请缩短该句或提高 --rate（当前%d）；'
                             '脚本不会截断台词。日志：%s' % (index, duration, slot, rate, log))
        run_logged([ffmpeg, '-nostdin', '-v', 'warning', '-n', '-i', str(raw),
                    '-af', 'atempo=%.8f,loudnorm=I=-18:TP=-2:LRA=7' % speed,
                    '-ac', '1', '-ar', str(SAMPLE_RATE), '-c:a', 'pcm_s16le', str(fitted)], log)
        content = read_pcm(fitted)
        if len(content) > round(slot * SAMPLE_RATE) * 2:
            raise RuntimeError('第%d句配音处理后仍超过时段，未截断。查看：%s' % (index, log))
        start = round(cue['start'] * SAMPLE_RATE) * 2
        full[start:start + len(content)] = content
        reports.append(dict(cue, raw_seconds=duration, tempo=speed,
                            spoken_seconds=len(content) / (2 * SAMPLE_RATE)))
    write_pcm(output / 'narration.wav', full)
    return reports


def timestamp(seconds, ass=False):
    scale = 100 if ass else 1000
    ticks = round(seconds * scale)
    seconds, fraction = divmod(ticks, scale)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return ('%d:%02d:%02d.%02d' if ass else '%02d:%02d:%02d,%03d') % (hours, minutes, seconds, fraction)


def write_subtitles(output, timeline):
    srt, lines = [], []
    for index, cue in enumerate(timeline['cues'], 1):
        text = cue['text'].replace('\r', '').replace('\n', ' ')
        srt.append('%d\n%s --> %s\n%s\n' % (index, timestamp(cue['start']), timestamp(cue['end']), text))
        # Plain narration must not become ASS formatting instructions.
        safe = text.replace('\\', '＼').replace('{', '｛').replace('}', '｝')
        lines.append('Dialogue: 0,%s,%s,Default,,0,0,0,,%s' % (
            timestamp(cue['start'], True), timestamp(cue['end'], True), safe))
    (output / 'subtitles.srt').write_text('\n'.join(srt), encoding='utf-8')
    header = '''[Script Info]
ScriptType: v4.00+
PlayResX: 1344
PlayResY: 768
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Heiti SC,42,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,0,0,0,0,100,100,0,0,1,2.5,1,2,70,70,54,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    (output / 'subtitles.ass').write_text(header + '\n'.join(lines) + '\n', encoding='utf-8')


def finish(source, output, timeline, voice, rate, narration=True):
    source = source.resolve()
    info = episode.inspect_video(source)
    expected = timeline['frames']
    duration = expected / 24
    if info['streams'][0]['frames'] != expected:
        raise ValueError('声音方案要求%d帧粗剪；当前为%s秒。请重新 assemble 并检查时间轴。'
                         % (expected, info['format']['duration']))
    ffmpeg = episode.ffmpeg_executable()
    output.mkdir(parents=True, exist_ok=False)
    log = output / 'finish.log'
    runner.json_write(output / 'timeline.used.json', timeline)
    print('输入粗剪：' + str(source), flush=True)
    print('中文声音：' + (voice if narration else '关闭旁白，仅听H3原声') + '；输出：' + str(output), flush=True)
    print('按当前剪辑合成%.2f秒；保留原生音轨。' % duration, flush=True)
    # Validate the native soundtrack before spending time generating narration.
    episode.extract_audio(ffmpeg, source, output / 'native.wav', duration)
    if narration:
        speech = narrate(ffmpeg, output, timeline, voice, rate, log)
    else:
        speech = []
        write_pcm(output / 'narration.wav', bytes(round(duration * SAMPLE_RATE) * 2))
    write_subtitles(output, timeline)
    # Only a quiet continuous bridge. H3's synchronized native track carries the actual effects.
    noise = ('anoisesrc=color=brown:amplitude=0.06:r=48000:d=%.8f:seed=42,'
             'highpass=f=35,lowpass=f=350,volume=0.25,'
             'afade=t=in:d=0.5,afade=t=out:st=%.8f:d=0.5' % (duration, duration - 0.5))
    intervals = '+'.join('between(t,%.8f,%.8f)' % (s['start'], s['start'] + s['spoken_seconds']) for s in speech)
    duck = "volume='if(%s,0.55,1)':eval=frame" % intervals if intervals else 'anull'
    mix = ('[0:a]%s[native];[1:a]pan=stereo|c0=c0|c1=c0[voice];'
           '[2:a]aformat=channel_layouts=stereo[bed];'
           '[native][voice][bed]amix=inputs=3:duration=first:normalize=0,'
           'alimiter=limit=0.95:level=0' % duck)
    run_logged([ffmpeg, '-nostdin', '-v', 'warning', '-n', '-i', str(output / 'native.wav'),
                '-i', str(output / 'narration.wav'), '-f', 'lavfi', '-i', noise,
                '-filter_complex', mix, '-t', str(duration), '-ac', '2', '-ar', '48000',
                '-c:a', 'pcm_s16le', str(output / 'mix.wav')], log)
    with wave.open(str(output / 'mix.wav'), 'rb') as audio:
        if (audio.getnframes(), audio.getnchannels(), audio.getframerate()) != (round(duration * SAMPLE_RATE), 2, SAMPLE_RATE):
            raise RuntimeError('混音长度/声道校验失败，查看：' + str(log))
    print('正在烧录字幕并合成声音……', flush=True)
    partial = output / 'sample.incomplete.mp4'
    run_logged([ffmpeg, '-nostdin', '-v', 'info', '-n', '-i', str(source),
                '-i', str(output / 'mix.wav'), '-map', '0:v:0', '-map', '1:a:0',
                '-vf', 'subtitles=subtitles.ass', '-r', '24', '-fps_mode', 'cfr',
                '-c:v', 'libx264', '-preset', 'fast', '-crf', '18', '-pix_fmt', 'yuv420p',
                '-video_track_timescale', '24000', '-c:a', 'aac', '-b:a', '192k',
                '-t', str(duration), '-movflags', '+faststart', str(partial)], log, cwd=output)
    if re.search(r'fontselect: failed to find.*glyph', log.read_text(encoding='utf-8'), re.I):
        raise RuntimeError('字幕字体缺字，未标记成片。检查Mac mini中文字体；日志：' + str(log))
    metadata = episode.inspect_video(partial)
    if metadata['streams'][0]['frames'] != expected:
        raise RuntimeError('最终样片帧数与当前剪辑不一致，未标记成片。查看：' + str(log))
    # Decode the encoded audio too: a successful video encode alone is insufficient.
    run_logged([ffmpeg, '-nostdin', '-v', 'error', '-i', str(partial),
                '-map', '0:a:0', '-f', 'null', '-'], log)
    final = output / 'sample.mp4'
    partial.replace(final)
    runner.json_write(output / 'finish-report.json', {
        'source': str(source), 'source_sha256': episode.fingerprint(source),
        'voice': voice, 'rate': rate, 'speech': speech, 'metadata': metadata,
        'ambience': 'native H3 synchronized audio plus quiet synthetic continuity bed',
        'audio': 'native H3 audio + optional Chinese off-screen narration; narration ducking 0.55',
        'narration_enabled': narration,
        'output': str(final), 'output_sha256': episode.fingerprint(final)})
    print('保留H3原声、带字幕的%.2f秒样片：%s' % (duration, final), flush=True)
    print('排查日志：' + str(log), flush=True)
    return final


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', help='指定新版完整带原声粗剪；旁边须有对应edit-report.json')
    parser.add_argument('--config', help='沿用h3_runner本机配置')
    parser.add_argument('--output', help='输出到一个尚不存在的新目录')
    parser.add_argument('--voice', help='指定 --list-voices 列出的完整普通话声音名称')
    parser.add_argument('--rate', type=int, default=160, help='macOS say语速，默认160；超长句最多再提速25%%')
    parser.add_argument('--no-narration', action='store_true', help='只听原生声音，保留说明字幕；不调用say')
    parser.add_argument('--list-voices', action='store_true', help='列出本机普通话声音后退出')
    parser.add_argument('--plan', action='store_true', help='仅查看旁白时间轴，不配音、不合成')
    args = parser.parse_args()
    if args.list_voices:
        voices = chinese_voices()
        print('\n'.join(voices) if voices else '没有普通话声音，请先在系统设置中下载。')
        return
    folder = runner.resolve_path(PILOT)
    timeline = load_timeline(folder)
    if args.plan:
        for cue in timeline['cues']:
            print('%.2f–%.2f秒：%s' % (cue['start'], cue['end'], cue['text']))
        return
    if not 80 <= args.rate <= 300:
        raise ValueError('--rate应在80到300之间。')
    voice = choose_voice(args.voice, chinese_voices()) if not args.no_narration else None
    settings = runner.load_settings(args.config)
    source = Path(args.input).expanduser().resolve() if args.input else find_cut(settings, folder)
    report = cut_report(source, folder)
    timeline = load_timeline(folder, {s['name']: s['actual_frames'] for s in report['shots']})
    output = (Path(args.output).expanduser().resolve() if args.output else
              episode.local_dir(settings, folder) / ('sound-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]))
    finish(source, output, timeline, voice, args.rate, narration=not args.no_narration)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print('失败：' + str(exc), file=sys.stderr)
        sys.exit(1)
