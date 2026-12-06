#!/usr/bin/env python3
"""Run controlled H3 prompt experiments and collect unmodified audiovisual outputs."""
import argparse
import csv
import datetime
import html
import json
from pathlib import Path
import shutil
import sys
import uuid

import episode
import h3_runner as runner

LAB = 'projects/穿越清朝当皇帝/prompt-tests/h3-lab001'
FIELDS = ('integrated_multimodal_description:', 'overall_soundscape:', 'non_diegetic_music:')


def load_lab():
    folder, manifest = episode.load_episode(LAB)
    fixed = None
    for case in manifest['shots']:
        key = tuple(case[k] for k in ('width', 'height', 'frames', 'steps', 'seed', 'image'))
        if fixed is not None and fixed != key:
            raise ValueError('对照测试的图片、种子和生成参数必须一致。')
        fixed = key
        image = episode.inside(folder, case['image'])
        if not image.is_file():
            raise ValueError('缺少实验首帧：' + str(image))
        text = episode.inside(folder, case['prompt_file']).read_text(encoding='utf-8')
        positions = [text.find(field) for field in FIELDS]
        if -1 in positions or positions != sorted(positions) or any(text.count(f) != 1 for f in FIELDS):
            raise ValueError('提示词须包含按官方顺序排列的三个字段：' + case['name'])
    return folder, manifest


def write_report(output, manifest, rows, state):
    runner.json_write(output / 'results.json', {'title': manifest['title'], 'state': state, 'cases': rows})
    columns = ['name', 'title', 'state', 'planned_seconds', 'video', 'source', 'sha256',
               'server_seconds', 'wall_seconds', 'expected_dialogue', 'error']
    with (output / 'summary.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
    cards = []
    for row in rows:
        name = html.escape(row['name'])
        video = ('<video controls playsinline preload="metadata" src="%s"></video>' % html.escape(row['video'], quote=True)
                 if row.get('video') else '<p class="waiting">尚无视频</p>')
        line = ('<p>预期台词（非识别结果）：<strong>%s</strong></p>' % html.escape(row['expected_dialogue'])
                if row.get('expected_dialogue') else '<p>本组不要求可辨识对白。</p>')
        prompt = (output / (row['name'] + '.prompt.txt')).read_text(encoding='utf-8')
        cards.append('<article><h2>%s · %s</h2>%s<p>%s</p><p>状态：%s</p>%s<p>%s</p>'
                     '<details><summary>查看实际英文提示词</summary><pre>%s</pre></details></article>' % (
                         name, html.escape(row['title']), video, html.escape(row['hypothesis']),
                         html.escape(row['state']), line, html.escape(row.get('error', '')),
                         html.escape(prompt)))
    page = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>H3提示词对照测试</title>
<style>body{font:16px system-ui;margin:24px;background:#172130;color:#eee}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:18px}article{background:#253347;padding:18px;border-radius:12px}video{width:100%;background:#080d14}p{line-height:1.65}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}h2{font-size:20px}.waiting{min-height:100px}</style>
<h1>同一镜头，三种声音方案</h1><p>这是独立方案比较，不是连续剧情。逐条播放并打开播放器音量；不要同时播放多条。视频原字节复制，保留H3生成的全部原声，没有系统配音、后期音效或烧录字幕。</p>
<p>固定首帧、种子与生成参数，但H3联合生成音画，修改声音提示词也可能改变画面。生成成功不代表动作、中文或声音已通过验收。</p><main>'''
    (output / 'compare.html').write_text(page + ''.join(cards) + '</main></html>', encoding='utf-8')


def source_timing(source):
    try:
        results = json.loads((source.parent / 'results.json').read_text(encoding='utf-8'))
        return next(row for row in results if row.get('file') == source.name)
    except (OSError, ValueError, StopIteration, TypeError):
        return {}


def run_lab(settings, folder, manifest, names, reuse=False):
    output = (episode.local_dir(settings, folder) /
              ('run-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]))
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    for name in names:
        case = episode.find_shot(manifest, name)
        prompt = episode.inside(folder, case['prompt_file'])
        shutil.copy2(prompt, output / (name + '.prompt.txt'))
        rows.append(dict(name=name, title=case['title'], hypothesis=case['hypothesis'],
                         expected_dialogue=case.get('expected_dialogue', ''),
                         planned_seconds=case['frames']/24, state='pending', video='', error=''))
    image = episode.inside(folder, manifest['shots'][0]['image'])
    shutil.copy2(image, output / 'first-frame.png')
    runner.json_write(output / 'experiment.used.json', {
        'manifest': manifest, 'selected_cases': names, 'reuse': reuse,
        'image_sha256': episode.fingerprint(image), 'manifest_sha256': episode.fingerprint(folder / 'shots.json')})
    (output / 'review.md').write_text('# 人工验收（未自动检查）\n\n' + '\n'.join(
        '## %s\n\n- [ ] 身体与座椅确实随颠簸运动\n- [ ] 男主从读资料转为警觉\n- [ ] 脸与道具没有明显变形\n- [ ] 引擎底声持续，动作声对齐\n'
        '- [ ] 中文广播符合本组预期，无随机英文\n- [ ] 配乐符合本组预期且不盖过声音\n\n观察记录：\n' % name for name in names), encoding='utf-8')
    write_report(output, manifest, rows, 'running')
    print('本次实验目录：' + str(output), flush=True)
    print('播放对比：' + str(output / 'compare.html'), flush=True)
    for row in rows:
        name = row['name']
        try:
            row['state'] = 'running'
            write_report(output, manifest, rows, 'running')
            if not reuse:
                code = episode.generate(settings, folder, manifest, name)
                if code:
                    raise RuntimeError('实验%s生成失败（退出码%d）；原始批次日志和服务日志见上方。' % (name, code))
            # Explicit collection is scoped to the current image/prompt/parameters.
            episode.collect_latest(settings, folder, manifest, [name])
            source = episode.selected_inputs(settings, folder, manifest, [name])[0][1]
            target = output / (name + '.mp4')
            partial = output / (name + '.mp4.incomplete')
            shutil.copy2(source, partial)
            digest = episode.fingerprint(source)
            if episode.fingerprint(partial) != digest:
                raise RuntimeError('原片复制哈希不匹配，未标记完成。')
            partial.replace(target)
            timing = source_timing(source)
            row.update(state='ready_for_review', source=str(source), sha256=digest,
                       video=target.name, server_seconds=timing.get('server_seconds', ''),
                       wall_seconds=timing.get('wall_seconds', ''))
            write_report(output, manifest, rows, 'running')
        except Exception as exc:
            row.update(state='failed', error=str(exc))
            write_report(output, manifest, rows, 'failed')
            print('实验停止：%s\n已完成的原片保留。播放对比：%s' % (exc, output/'compare.html'), flush=True)
            return 1
    write_report(output, manifest, rows, 'ready_for_review')
    print('已生成并保留原声音视频；仍待人工检查。播放对比：' + str(output/'compare.html'), flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', action='store_true', help='只查看实验计划，不启动模型')
    parser.add_argument('--case', action='append', choices=['A', 'B', 'C'], help='只测指定方案，可重复；默认三组')
    parser.add_argument('--skip-generation', action='store_true', help='复用当前提示词对应的已有成功原片，重新汇总对比页')
    parser.add_argument('--config', help='沿用现有本机配置')
    args = parser.parse_args()
    folder, manifest = load_lab()
    names = args.case or [case['name'] for case in manifest['shots']]
    if len(names) != len(set(names)):
        raise ValueError('实验方案不能重复。')
    if args.plan:
        print(manifest['title'])
        for name in names:
            case = episode.find_shot(manifest, name)
            print('%s %s | %.2f秒，%d步，seed=%d\n  %s' % (
                name, case['title'], case['frames']/24, case['steps'], case['seed'], case['hypothesis']))
        return 0
    return run_lab(runner.load_settings(args.config), folder, manifest, names, reuse=args.skip_generation)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print('已停止实验客户端；服务已接受的任务可能继续运行。', file=sys.stderr)
        sys.exit(130)
    except (OSError, ValueError, RuntimeError) as exc:
        print('失败：' + str(exc), file=sys.stderr)
        sys.exit(1)
