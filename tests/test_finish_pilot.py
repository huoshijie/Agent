"""Sound-stage safeguards independent of H3 and local voice availability."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import episode
import finish_pilot as finish


class FinishTests(unittest.TestCase):
    def test_overlapping_subtitles_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'sound').mkdir()
            (root / 'shots.json').write_text(json.dumps({'shots': [{'name': 'p01', 'edit': {'duration': 10}}]}))
            data = {'fps': 24, 'cues': [
                {'shot': 'p01', 'offset': 0, 'until': 4, 'text': '一句'},
                {'shot': 'p01', 'offset': 3, 'until': 5, 'text': '重叠'}]}
            (root / 'sound/timeline.json').write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, '重叠'):
                finish.load_timeline(root)

    def test_voice_never_silently_falls_back_to_english(self):
        with self.assertRaisesRegex(RuntimeError, '普通话'):
            finish.choose_voice(None, [])
        with self.assertRaises(ValueError):
            finish.choose_voice('English', ['Tingting'])
        self.assertEqual(finish.choose_voice(None, ['Tingting', 'Eddy (中文（中国大陆）)']),
                         'Eddy (中文（中国大陆）)')

    def test_latest_partial_or_reordered_cut_does_not_replace_full_cut(self):
        folder = episode.runner.resolve_path(finish.PILOT)
        timeline = finish.load_timeline(folder)
        names = [s['name'] for s in json.loads((folder / 'shots.json').read_text())['shots']]
        with tempfile.TemporaryDirectory() as temporary:
            settings = {'output_root': Path(temporary)}
            base = episode.local_dir(settings, folder)
            for name, selected, frames in [('edit-good', names, timeline['frames']),
                                           ('edit-partial', names[:2], 216),
                                           ('edit-reversed', names[::-1], timeline['frames'])]:
                path = base / name
                path.mkdir(parents=True)
                (path / 'rough-cut.mp4').touch()
                (path / 'edit-report.json').write_text(json.dumps({
                    'shots': [{'name': n} for n in selected], 'audio': 'native_required',
                    'manifest_sha256': episode.fingerprint(folder / 'shots.json'),
                    'metadata': {'streams': [{'frames': frames}]}}))
            self.assertEqual(finish.find_cut(settings, folder).parent.name, 'edit-good')

    def test_wrong_input_duration_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with mock.patch.object(episode, 'inspect_video', return_value={
                    'streams': [{'frames': 599}], 'format': {'duration': 599 / 24}}):
                with self.assertRaisesRegex(ValueError, '1176帧'):
                    finish.finish(root / 'source.mp4', root / 'output', {'frames': 1176}, 'voice', 160)
            self.assertFalse((root / 'output').exists())

    def test_long_speech_is_rejected_instead_of_cut_off(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            def fake_command(command, log):
                if command[-1].endswith('.raw.wav'):
                    finish.write_pcm(Path(command[-1]), b'\x01\x00' * finish.SAMPLE_RATE * 5)
            timeline = {'duration': 25, 'cues': [{'start': 0.1, 'end': 2, 'text': '太长的声音'}]}
            with mock.patch.object(finish, 'run_logged', side_effect=fake_command):
                with self.assertRaisesRegex(ValueError, '不会截断'):
                    finish.narrate('ffmpeg', root, timeline, 'voice', 140, root / 'log')
            self.assertFalse((root / 'narration.wav').exists())

    def test_subtitles_share_timebase_and_escape_ass_commands(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            finish.write_subtitles(root, {'cues': [{'start': 22.05, 'end': 24.85,
                                                  'text': '你好{\\b1}'}]})
            self.assertIn('00:00:22,050 --> 00:00:24,850', (root / 'subtitles.srt').read_text())
            ass = (root / 'subtitles.ass').read_text()
            self.assertIn('0:00:22.05,0:00:24.85', ass)
            self.assertNotIn('{\\b1}', ass)

    def test_relative_subtitles_follow_actual_shot_lengths(self):
        folder = episode.runner.resolve_path(finish.PILOT)
        original = finish.load_timeline(folder)
        extended = finish.load_timeline(folder, {'p01': 240})
        self.assertEqual(original['frames'], 1176)
        self.assertEqual(extended['frames'], 1200)
        self.assertEqual(extended['cues'][1]['start'], original['cues'][1]['start'] + 1)
        with self.assertRaisesRegex(ValueError, '超过实际'):
            finish.load_timeline(folder, {'p01': 48})


if __name__ == '__main__':
    unittest.main()
