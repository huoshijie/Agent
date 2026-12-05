import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import episode

LEGACY = 'projects/穿越清朝当皇帝/episodes/ep001'


class EpisodeTests(unittest.TestCase):
    def settings(self, directory):
        return {'output_root': Path(directory)}

    def test_manifest_has_ten_valid_shots_and_rejects_path_escape(self):
        folder, manifest = episode.load_episode(LEGACY)
        self.assertEqual(len(manifest['shots']), 10)
        self.assertAlmostEqual(sum(s['frames'] for s in manifest['shots']) / 24, 75.0416667)
        with self.assertRaises(ValueError):
            episode.inside(folder, '../../outside.png')

    def test_generation_without_first_frame_stops_before_inference(self):
        folder, manifest = episode.load_episode(LEGACY)
        with tempfile.TemporaryDirectory() as empty, patch('episode.subprocess.run') as run:
            with self.assertRaisesRegex(ValueError, '首帧尚未制作'):
                episode.generate({}, Path(empty), manifest, 's001')
            run.assert_not_called()

    def test_selection_preserves_manifest_order_and_detects_modified_files(self):
        folder, manifest = episode.load_episode(LEGACY)
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            settings = self.settings(temporary)
            video = Path(temporary) / '有 空格.mp4'
            video.write_bytes(b'placeholder; not an actual encoded video')
            for name in ('s002', 's001'):
                episode.select_take(settings, folder, name, video)
            with self.assertRaisesRegex(ValueError, '未选片：s003'):
                episode.selected_inputs(settings, folder, manifest)
            inputs = episode.selected_inputs(settings, folder, manifest, ['s001', 's002'])
            self.assertEqual([s['name'] for s, _ in inputs], ['s001', 's002'])
            video.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, '内容已改变'):
                episode.selected_inputs(settings, folder, manifest, ['s001'])

    def test_video_validation_uses_bundled_ffmpeg_without_ffprobe(self):
        from unittest.mock import Mock
        package = Mock()
        def decoded():
            yield {'size': (1344, 768), 'fps': 24}
            yield b'first decoded frame'
        package.read_frames.side_effect = lambda path: decoded()
        package.count_frames_and_secs.return_value = (48, 2.0)
        with patch('episode.ffmpeg_package', return_value=package):
            metadata = episode.inspect_video(Path('test.mp4'))
        self.assertEqual(metadata['format']['duration'], 2.0)
        self.assertEqual(metadata['streams'][0]['frames'], 48)
        package.count_frames_and_secs.assert_called_once_with('test.mp4')

    def test_video_validation_rejects_wrong_size_rate_and_empty_video(self):
        from unittest.mock import Mock
        for size, fps in (((640, 360), 24), ((1344, 768), 30)):
            with self.subTest(size=size, fps=fps):
                package = Mock()
                def decoded():
                    yield {'size': size, 'fps': fps}
                    yield b'frame'
                package.read_frames.side_effect = lambda path: decoded()
                with patch('episode.ffmpeg_package', return_value=package):
                    with self.assertRaises(RuntimeError):
                        episode.inspect_video(Path('test.mp4'))
                package.count_frames_and_secs.assert_not_called()
        package = Mock()
        package.read_frames.return_value = iter([{'size': (1344, 768), 'fps': 24}])
        # Use a generator to model the real library's closeable iterator.
        def empty():
            yield {'size': (1344, 768), 'fps': 24}
        package.read_frames.side_effect = lambda path: empty()
        with patch('episode.ffmpeg_package', return_value=package):
            with self.assertRaises(StopIteration):
                episode.inspect_video(Path('empty.mp4'))

    def test_assembly_normalizes_and_uses_explicit_order(self):
        folder, manifest = episode.load_episode(LEGACY)
        commands = []
        def fake_run(command, **kwargs):
            commands.append(command)
            Path(command[-1]).write_bytes(b'mocked output; not a real MP4')
        metadata = {'streams': [{'width': 1344, 'height': 768, 'avg_frame_rate': '24/1', 'frames': 288}],
                    'format': {'duration': '12.0'}}
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            settings = self.settings(temporary)
            video = Path(temporary) / "selected 'take.mp4"
            video.write_bytes(b'mock input')
            for name in ('s001', 's002'):
                episode.select_take(settings, folder, name, video)
            with patch('episode.ffmpeg_executable', return_value='/mock/bin/ffmpeg'), \
                 patch('episode.subprocess.run', side_effect=fake_run), \
                 patch('episode.inspect_video', side_effect=[metadata, metadata, {'streams': [{'frames': 576}], 'format': {'duration': 24.0}}]):
                episode.assemble(settings, folder, manifest, ['s002', 's001'])
            report = next(Path(temporary).rglob('edit-report.json'))
            self.assertEqual([s['name'] for s in json.loads(report.read_text())['shots']], ['s002', 's001'])
            self.assertTrue((report.parent / 'rough-cut.mp4').is_file())
            self.assertEqual(len(commands), 3)
            self.assertTrue(all('-an' in cmd and '-nostdin' in cmd for cmd in commands))
            self.assertIn('libx264', commands[0])


    def test_default_pilot_is_new_49_second_native_audio_plan(self):
        _, manifest = episode.load_episode(episode.DEFAULT_EPISODE)
        self.assertEqual([s['name'] for s in manifest['shots']], ['p01', 'p02', 'p03', 'p04', 'p05', 'p06'])
        self.assertEqual(sum(episode.edit_settings(s)['frames'] for s in manifest['shots']), 1176)
        self.assertEqual(manifest['audio_mode'], 'native_required')
        self.assertEqual(max(s['frames'] for s in manifest['shots']), 226)
        self.assertFalse((episode.runner.ROOT / 'projects/穿越清朝当皇帝/episodes/ep001-pilot001').exists())

    def test_rejects_bad_trim_and_selection_preserves_default_duration(self):
        for edit in ({'start': -1}, {'start': float('nan')}, {'duration': 0}, {'duration': float('inf')}, {'duration': 0.001}):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                episode.edit_settings({'edit': edit})
        folder, manifest = episode.load_episode(episode.DEFAULT_EPISODE)
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            video = Path(temporary) / 'take.mp4'
            video.write_bytes(b'mock')
            settings = self.settings(temporary)
            episode.select_take(settings, folder, 'p01', video, edit={'start': 0.125})
            inputs = episode.selected_inputs(settings, folder, manifest, ['p01'])
            edit = episode.edit_settings(inputs[0][0])
            self.assertEqual(edit['start_frame'], 3)
            self.assertEqual(edit['frames'], 216)

    def test_short_take_does_not_become_a_successful_edit(self):
        folder, manifest = episode.load_episode(episode.DEFAULT_EPISODE)
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            video = Path(temporary) / 'short.mp4'; video.write_bytes(b'mock')
            settings = self.settings(temporary)
            episode.select_take(settings, folder, 'p01', video)
            def fake_run(command, **kwargs):
                Path(command[-1]).write_bytes(b'mocked video')
            with patch('episode.ffmpeg_executable', return_value='/mock/ffmpeg'), patch('episode.subprocess.run', side_effect=fake_run), patch('episode.inspect_video', return_value={'streams': [{'frames': 24}]}):
                with self.assertRaisesRegex(RuntimeError, '素材不足'):
                    episode.assemble(settings, folder, manifest, ['p01'])
            self.assertEqual(list(Path(temporary).rglob('rough-cut.mp4')), [])

    def test_collect_does_not_reuse_changed_image_or_old_short_parameters(self):
        folder, manifest = episode.load_episode(episode.DEFAULT_EPISODE)
        shot = manifest['shots'][0]
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            settings = {'output_root': root, 'seed': 42}
            batch = root/'qing-test'; batch.mkdir()
            video = batch/'take.mp4'; video.write_bytes(b'mocked take')
            plan = {'title': manifest['title']+' / p01', 'seed': 42,
                    'prompt': episode.inside(folder, shot['prompt_file']).read_text(), 'image_sha256': 'old-image'}
            (batch/'plan.json').write_text(json.dumps(plan))
            (batch/'results.json').write_text(json.dumps([dict(shot, state='done', file=video.name)]))
            with self.assertRaisesRegex(ValueError, '未找到'):
                episode.collect_latest(settings, folder, manifest, ['p01'])
            self.assertFalse(episode.selection_path(settings, folder).exists())
            plan['image_sha256'] = episode.fingerprint(episode.inside(folder, shot['image']))
            (batch/'plan.json').write_text(json.dumps(plan))
            (batch/'results.json').write_text(json.dumps([dict(shot, frames=124, state='done', file=video.name)]))
            with self.assertRaisesRegex(ValueError, '未找到'):
                episode.collect_latest(settings, folder, manifest, ['p01'])
            (batch/'results.json').write_text(json.dumps([dict(shot, state='done', file=video.name)]))
            episode.collect_latest(settings, folder, manifest, ['p01'])
            self.assertEqual(episode.selected_inputs(settings, folder, manifest, ['p01'])[0][1], video.resolve())


if __name__ == '__main__':
    unittest.main()
